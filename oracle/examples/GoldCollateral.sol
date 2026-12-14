// SPDX-License-Identifier: MIT
pragma solidity ^0.8.20;

import {IMarketApiOracle} from "../contracts/IMarketApiOracle.sol";

/// @notice Example: value an amount of gold (in troy ounces, 18 decimals) in USD using the pull pattern.
///         Your backend fetches a signed report from the API; the user's transaction passes it in, the oracle
///         verifies and stores it, and the contract reads it back with a freshness requirement, all at once.
contract GoldCollateral {
    IMarketApiOracle public immutable oracle;
    bytes32 public constant XAUUSD = keccak256("XAUUSD");
    uint256 public constant MAX_AGE = 120; // seconds

    constructor(IMarketApiOracle oracle_) {
        oracle = oracle_;
    }

    /// @return usd value in USD with 8 decimals
    function valueOf(uint256 ounces18, IMarketApiOracle.PriceReport calldata report, bytes calldata signature)
        external returns (uint256 usd)
    {
        oracle.submit(report, signature); // false if a newer price is already stored: fine, we read that one
        (int256 price,) = oracle.getPriceNoOlderThan(XAUUSD, MAX_AGE); // reverts if closed, halted or stale
        usd = ounces18 * uint256(price) / 1e18;
    }
}
