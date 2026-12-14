// SPDX-License-Identifier: MIT
pragma solidity ^0.8.20;

/// @title IMarketApiOracle: what a consumer contract needs from the MarketAPI price oracle.
/// @notice Prices have 8 decimals. feedId = keccak256(bytes(symbol)), e.g. keccak256("XAUUSD").
///         marketStatus: 1 OPEN, 2 CLOSED (last official price before the close), 3 HALTED.
interface IMarketApiOracle {
    struct PriceReport {
        bytes32 feedId;
        int256 price;
        uint64 timestamp;
        uint64 validUntil;
        uint8 marketStatus;
        uint32 spreadBps;
    }

    /// Verify a signed report (EIP-712) and store it. Returns false (no revert) if an equal or newer price is stored.
    function submit(PriceReport calldata r, bytes calldata sig) external returns (bool updated);

    /// Several reports in one transaction; an invalid one is skipped. Returns how many feeds were updated.
    function submitBatch(PriceReport[] calldata rs, bytes[] calldata sigs) external returns (uint256 updated);

    /// The safe default: only a live price (market OPEN) at most maxAge seconds old, else it reverts.
    function getPriceNoOlderThan(bytes32 feedId, uint256 maxAge) external view returns (int256 price, uint64 timestamp);

    /// Latest stored price with its market status; reverts if there is none or the circuit breaker tripped.
    function getPrice(bytes32 feedId) external view returns (int256 price, uint64 timestamp, uint8 marketStatus,
        uint32 spreadBps);

    /// Full state of a feed; never reverts (zeros before the first report).
    function latestReport(bytes32 feedId) external view returns (int256 price, uint64 timestamp, uint8 marketStatus,
        uint32 spreadBps, uint32 maxDeviationBps, bool tripped);

    function isMarketOpen(bytes32 feedId) external view returns (bool);

    function verify(PriceReport calldata r, bytes calldata sig) external view returns (bool);

    function DECIMALS() external view returns (uint8);
}
