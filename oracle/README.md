# MarketAPI price oracle

Signed forex and precious-metal prices that smart contracts verify on-chain. Prices come from independent price
sources, are signed off-chain (EIP-712) and checked by a verifier contract on **Optimism**, with market status
(open, closed, halted), a validity window and a per-feed circuit breaker.

- Documentation: https://app.marketapi.app/docs/oracle
- Overview: https://app.marketapi.app/oracle
- Networks, contract addresses and feeds (always current, JSON): https://api.marketapi.app/v1/oracle/catalog

## How it works (pull pattern)

1. Your backend asks the API for a signed report:
   `GET https://api.marketapi.app/v1/oracle/report?symbols=XAUUSD&chain_id=10`
   with `Authorization: Bearer <key>` (an API key with the `read:oracle` scope; billed per signed report).
2. Your transaction passes the report and its signature to the verifier contract's `submit`, which checks the
   signature, the expiry (the report's `valid_until`, a few minutes at most), the chain and the circuit breaker, then stores the price.
3. In the same transaction your contract reads it with `getPriceNoOlderThan(feedId, maxAge)`, which reverts unless
   the market is open and the price is fresh enough.

Prices that customers request are also pushed on-chain from time to time, but never rely on a stored price without a
freshness check.

## Feeds and units

| | |
|---|---|
| Feed ID | `keccak256(bytes(symbol))`, e.g. `keccak256("XAUUSD")`; permanent |
| Decimals | 8 |
| `marketStatus` | 1 OPEN, 2 CLOSED (last official price before the close, e.g. at weekends), 3 HALTED |
| `spreadBps` | bid-ask spread in basis points (also reflects how far apart the sources are) |
| Report type (EIP-712) | `PriceReport(bytes32 feedId,int256 price,uint64 timestamp,uint64 validUntil,uint8 marketStatus,uint32 spreadBps)`, domain name `MarketAPI Oracle`, version `2` |

The list of feeds and the verifier address on each network are in the catalog above.

## Contract functions

| Function | Use |
|---|---|
| `submit(PriceReport r, bytes sig) returns (bool)` | verify and store; returns false if an equal or newer price is stored |
| `submitBatch(PriceReport[] rs, bytes[] sigs)` | several feeds in one transaction; invalid entries are skipped |
| `getPriceNoOlderThan(bytes32 feedId, uint256 maxAge)` | **the safe default for trading actions**: open market and fresh only |
| `getPrice(bytes32 feedId)` | latest stored price, timestamp, market status, spread |
| `latestReport(bytes32 feedId)` | full state, never reverts |
| `isMarketOpen(bytes32 feedId)` | |

`contracts/MarketApiFeedAdapter.sol` is a Chainlink-compatible adapter (`AggregatorV3Interface`: `latestRoundData`,
`decimals`, `description`) that can be deployed for a feed, for protocols that already read Chainlink feeds; check
`updatedAt` for staleness as with any feed.

## Files

| File | |
|---|---|
| `contracts/IMarketApiOracle.sol` | the interface a consumer imports |
| `contracts/MarketApiOracle.sol` | the verifier contract (the source verified on the block explorer) |
| `contracts/MarketApiFeedAdapter.sol` | the Chainlink-compatible adapter |
| `abi/MarketApiOracle.human.json` | human-readable ABI (ethers, viem) |
| `examples/GoldCollateral.sol` | a consumer contract using the pull pattern |
| `examples/submit-and-read.mjs` | fetch a signed report and submit it with ethers v6 |

When the catalog lists a testnet (e.g. Optimism Sepolia, chain ID 11155420), test there first; testnets have no service
guarantees.

License: MIT.
