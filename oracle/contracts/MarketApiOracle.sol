// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;

/// @title MarketApiOracle v2: verifies signed price reports (EIP-712) with market status, a validity window and a
///        per-feed circuit breaker, and stores the newest report per feed.
/// @notice Report: PriceReport(bytes32 feedId,int256 price,uint64 timestamp,uint64 validUntil,uint8 marketStatus,
///         uint32 spreadBps). marketStatus 1 OPEN, 2 CLOSED (official last price before the close), 3 HALTED.
///         Consumers SHOULD read getPriceNoOlderThan (OPEN and fresh only) or check the status themselves.
contract MarketApiOracle {
    struct PriceReport {
        bytes32 feedId;
        int256 price;
        uint64 timestamp;
        uint64 validUntil;
        uint8 marketStatus;
        uint32 spreadBps;
    }

    struct Feed {
        int192 price; // slot 1
        uint64 timestamp;
        uint8 marketStatus; // slot 2
        uint32 spreadBps;
        uint32 maxDeviationBps; // 0 = circuit breaker off
        bool tripped;
        bool acceptNext; // set by resetFeed: the next report skips the deviation check once
    }

    uint8 public constant DECIMALS = 8;
    uint8 public constant OPEN = 1;
    uint8 public constant CLOSED = 2;
    uint8 public constant HALTED = 3;
    uint256 public constant MAX_FUTURE_SKEW = 60;
    bytes32 public constant REPORT_TYPEHASH = keccak256(
        "PriceReport(bytes32 feedId,int256 price,uint64 timestamp,uint64 validUntil,uint8 marketStatus,uint32 spreadBps)"
    );
    bytes32 private constant DOMAIN_TYPEHASH =
        keccak256("EIP712Domain(string name,string version,uint256 chainId,address verifyingContract)");
    bytes32 private constant NAME_HASH = keccak256("MarketAPI Oracle");
    bytes32 private constant VERSION_HASH = keccak256("2");
    uint256 private constant HALF_N = 0x7FFFFFFFFFFFFFFFFFFFFFFFFFFFFFFF5D576E7357A4501DDFE92F46681B20A0;

    bytes32 private immutable _cachedDomainSeparator;
    uint256 private immutable _cachedChainId;

    address public owner;
    address public pendingOwner;
    bool public paused;
    mapping(address => bool) public isSigner;
    mapping(bytes32 => Feed) private _feeds;

    event SignerSet(address indexed signer, bool allowed);
    event BatchItemSkipped(bytes32 indexed feedId);
    event PriceUpdated(bytes32 indexed feedId, int256 price, uint64 timestamp, uint8 marketStatus, uint32 spreadBps,
                       address indexed submitter);
    event CircuitBreakerTripped(bytes32 indexed feedId, int256 storedPrice, int256 rejectedPrice, uint256 deviationBps);
    event FeedReset(bytes32 indexed feedId);
    event MaxDeviationSet(bytes32 indexed feedId, uint32 bps);
    event PausedSet(bool paused);
    event OwnershipTransferStarted(address indexed previousOwner, address indexed newOwner);
    event OwnershipTransferred(address indexed previousOwner, address indexed newOwner);

    error NotOwner();
    error NotPendingOwner();
    error IsPaused();
    error InvalidSignature();
    error FutureTimestamp();
    error ReportExpired();
    error InvalidPrice();
    error InvalidStatus();
    error NoPrice();
    error FeedTripped(bytes32 feedId);
    error MarketNotOpen(uint8 marketStatus);
    error PriceTooOld(uint256 age, uint256 maxAge);
    error ZeroAddress();

    modifier onlyOwner() {
        if (msg.sender != owner) revert NotOwner();
        _;
    }

    constructor(address initialOwner, address initialSigner) {
        if (initialOwner == address(0) || initialSigner == address(0)) revert ZeroAddress();
        owner = initialOwner;
        isSigner[initialSigner] = true;
        _cachedChainId = block.chainid;
        _cachedDomainSeparator = _buildDomainSeparator();
        emit OwnershipTransferred(address(0), initialOwner);
        emit SignerSet(initialSigner, true);
    }

    // ------------------------------------------------------------------ verification
    function domainSeparator() public view returns (bytes32) {
        return block.chainid == _cachedChainId ? _cachedDomainSeparator : _buildDomainSeparator();
    }

    function hashReport(PriceReport calldata r) public view returns (bytes32) {
        bytes32 structHash = keccak256(
            abi.encode(REPORT_TYPEHASH, r.feedId, r.price, r.timestamp, r.validUntil, r.marketStatus, r.spreadBps)
        );
        return keccak256(abi.encodePacked("\x19\x01", domainSeparator(), structHash));
    }

    function recoverSigner(PriceReport calldata r, bytes calldata sig) public view returns (address signer) {
        if (sig.length != 65) return address(0);
        bytes32 rr = bytes32(sig[0:32]);
        bytes32 ss = bytes32(sig[32:64]);
        uint8 v = uint8(sig[64]);
        if (uint256(ss) > HALF_N || (v != 27 && v != 28)) return address(0);
        signer = ecrecover(hashReport(r), v, rr, ss);
    }

    function verify(PriceReport calldata r, bytes calldata sig) public view returns (bool) {
        address s = recoverSigner(r, sig);
        return s != address(0) && isSigner[s];
    }

    // ------------------------------------------------------------------ updates
    /// @notice Verify and store a report. Not newer than the stored one: ignored (false, no revert). A jump larger
    ///         than the feed's maximum deviation trips the circuit breaker instead (false; the trip is recorded).
    function submit(PriceReport calldata r, bytes calldata sig) external returns (bool updated) {
        if (paused) revert IsPaused();
        if (!verify(r, sig)) revert InvalidSignature();
        if (block.timestamp > r.validUntil) revert ReportExpired();
        if (r.price <= 0 || r.price > type(int192).max) revert InvalidPrice();
        if (r.marketStatus < OPEN || r.marketStatus > HALTED) revert InvalidStatus();
        if (r.timestamp > block.timestamp + MAX_FUTURE_SKEW) revert FutureTimestamp();
        Feed storage f = _feeds[r.feedId];
        if (f.tripped) revert FeedTripped(r.feedId);
        bool newer = r.timestamp > f.timestamp || (r.timestamp == f.timestamp && r.marketStatus != f.marketStatus);
        if (!newer) return false;
        if (f.acceptNext) {
            f.acceptNext = false;
        } else if (f.maxDeviationBps != 0 && f.timestamp != 0) {
            int256 old = f.price;
            uint256 diff = uint256(r.price > old ? r.price - old : old - r.price);
            uint256 dev = diff * 10000 / uint256(old);
            if (dev > f.maxDeviationBps) {
                f.tripped = true;
                emit CircuitBreakerTripped(r.feedId, old, r.price, dev);
                return false;
            }
        }
        f.price = int192(r.price);
        f.timestamp = r.timestamp;
        f.marketStatus = r.marketStatus;
        f.spreadBps = r.spreadBps;
        emit PriceUpdated(r.feedId, r.price, r.timestamp, r.marketStatus, r.spreadBps, msg.sender);
        return true;
    }

    /// @notice Submit several reports in one transaction (cheaper for relayers). Each report goes through the same
    ///         checks as submit(); a report that fails (expired, tripped feed, bad signature) is skipped and the
    ///         others still apply. Returns how many feeds were updated.
    function submitBatch(PriceReport[] calldata rs, bytes[] calldata sigs) external returns (uint256 updated) {
        require(rs.length == sigs.length, "length mismatch");
        for (uint256 i = 0; i < rs.length; i++) {
            try this.submit(rs[i], sigs[i]) returns (bool ok) {
                if (ok) updated++;
            } catch {
                emit BatchItemSkipped(rs[i].feedId);
            }
        }
    }

    // ------------------------------------------------------------------ reads
    /// @notice Full state of a feed (never reverts; zeros if no report yet).
    function latestReport(bytes32 feedId) external view returns (int256 price, uint64 timestamp, uint8 marketStatus,
        uint32 spreadBps, uint32 maxDeviationBps, bool tripped)
    {
        Feed memory f = _feeds[feedId];
        return (f.price, f.timestamp, f.marketStatus, f.spreadBps, f.maxDeviationBps, f.tripped);
    }

    /// @notice Last stored price with its market status. Reverts if none or the feed is tripped.
    function getPrice(bytes32 feedId) public view returns (int256 price, uint64 timestamp, uint8 marketStatus,
        uint32 spreadBps)
    {
        Feed memory f = _feeds[feedId];
        if (f.timestamp == 0) revert NoPrice();
        if (f.tripped) revert FeedTripped(feedId);
        return (f.price, f.timestamp, f.marketStatus, f.spreadBps);
    }

    /// @notice The safe default for consumers: only a LIVE price (market OPEN) at most maxAge seconds old.
    function getPriceNoOlderThan(bytes32 feedId, uint256 maxAge) external view returns (int256 price, uint64 timestamp) {
        uint8 status;
        (price, timestamp, status,) = getPrice(feedId);
        if (status != OPEN) revert MarketNotOpen(status);
        uint256 age = block.timestamp > timestamp ? block.timestamp - timestamp : 0;
        if (age > maxAge) revert PriceTooOld(age, maxAge);
    }

    function isMarketOpen(bytes32 feedId) external view returns (bool) {
        Feed memory f = _feeds[feedId];
        return f.timestamp != 0 && !f.tripped && f.marketStatus == OPEN;
    }

    // ------------------------------------------------------------------ administration
    function setMaxDeviation(bytes32 feedId, uint32 bps) external onlyOwner {
        _feeds[feedId].maxDeviationBps = bps;
        emit MaxDeviationSet(feedId, bps);
    }

    /// @notice After checking a tripped feed: re-open it; the next report is accepted without the deviation check.
    function resetFeed(bytes32 feedId) external onlyOwner {
        Feed storage f = _feeds[feedId];
        f.tripped = false;
        f.acceptNext = true;
        emit FeedReset(feedId);
    }

    function setSigner(address signer, bool allowed) external onlyOwner {
        if (signer == address(0)) revert ZeroAddress();
        isSigner[signer] = allowed;
        emit SignerSet(signer, allowed);
    }

    function setPaused(bool p) external onlyOwner {
        paused = p;
        emit PausedSet(p);
    }

    function transferOwnership(address newOwner) external onlyOwner {
        pendingOwner = newOwner;
        emit OwnershipTransferStarted(owner, newOwner);
    }

    function acceptOwnership() external {
        if (msg.sender != pendingOwner) revert NotPendingOwner();
        emit OwnershipTransferred(owner, msg.sender);
        owner = msg.sender;
        pendingOwner = address(0);
    }

    function _buildDomainSeparator() private view returns (bytes32) {
        return keccak256(abi.encode(DOMAIN_TYPEHASH, NAME_HASH, VERSION_HASH, block.chainid, address(this)));
    }
}
