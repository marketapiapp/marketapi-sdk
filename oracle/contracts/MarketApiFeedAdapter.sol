// SPDX-License-Identifier: MIT
pragma solidity 0.8.24;

interface IMarketApiOracleRead {
    function getPrice(bytes32 feedId) external view returns (int256 price, uint64 timestamp, uint8 marketStatus,
        uint32 spreadBps);
    function DECIMALS() external view returns (uint8);
}

/// @title MarketApiFeedAdapter: Chainlink AggregatorV3Interface view of one MarketApiOracle feed.
/// @notice Consumers MUST check updatedAt for staleness, exactly as with any Chainlink feed. Reverts while the
///         feed's circuit breaker is tripped. Outside market hours updatedAt is the last price before the close.
contract MarketApiFeedAdapter {
    IMarketApiOracleRead public immutable oracle;
    bytes32 public immutable feedId;
    string public description;

    error NoDataPresent();

    constructor(IMarketApiOracleRead oracle_, string memory symbol) {
        oracle = oracle_;
        feedId = keccak256(bytes(symbol));
        description = symbol;
    }

    function decimals() external view returns (uint8) {
        return oracle.DECIMALS();
    }

    function version() external pure returns (uint256) {
        return 1;
    }

    function latestRoundData()
        public view returns (uint80 roundId, int256 answer, uint256 startedAt, uint256 updatedAt, uint80 answeredInRound)
    {
        (int256 price, uint64 ts,,) = oracle.getPrice(feedId);
        roundId = uint80(ts); // the report timestamp identifies the round
        return (roundId, price, ts, ts, roundId);
    }

    function getRoundData(uint80 roundId_)
        external view returns (uint80, int256, uint256, uint256, uint80)
    {
        (uint80 r, int256 a, uint256 s, uint256 u, uint80 ar) = latestRoundData();
        if (roundId_ != r) revert NoDataPresent(); // only the latest round is kept on-chain
        return (r, a, s, u, ar);
    }
}
