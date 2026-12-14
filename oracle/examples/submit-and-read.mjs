// Fetch a signed gold report from MarketAPI and push it on-chain, then read the stored price.
// npm install ethers@6     node submit-and-read.mjs
// Environment: MARKETAPI_KEY (a key with the read:oracle scope), RPC_URL, PRIVATE_KEY (pays the gas).
import { ethers } from "ethers";

const API = "https://api.marketapi.app/v1";
const CHAIN_ID = 10; // Optimism; 11155420 for Optimism Sepolia (free testing)

const ABI = [
  "function submit((bytes32 feedId,int256 price,uint64 timestamp,uint64 validUntil,uint8 marketStatus,uint32 spreadBps) r, bytes sig) returns (bool)",
  "function getPrice(bytes32 feedId) view returns (int256 price, uint64 timestamp, uint8 marketStatus, uint32 spreadBps)",
];

const res = await fetch(`${API}/oracle/report?symbols=XAUUSD&chain_id=${CHAIN_ID}`, {
  headers: { Authorization: `Bearer ${process.env.MARKETAPI_KEY}` },
});
if (!res.ok) throw new Error(`API ${res.status}: ${await res.text()}`);
const { data, refused } = await res.json();
if (!data.length) throw new Error(`no report: ${JSON.stringify(refused)}`);
const r = data[0]; // also carries chain_id, verifier (the contract address), decimals, market, signer

const provider = new ethers.JsonRpcProvider(process.env.RPC_URL);
const wallet = new ethers.Wallet(process.env.PRIVATE_KEY, provider);
const oracle = new ethers.Contract(r.verifier, ABI, wallet);

const report = {
  feedId: r.feed_id, price: r.price, timestamp: r.timestamp,
  validUntil: r.valid_until, marketStatus: r.market_status, spreadBps: r.spread_bps,
};
const tx = await oracle.submit(report, r.signature);
await tx.wait();

const [price, ts, status] = await oracle.getPrice(r.feed_id);
console.log(`XAUUSD ${ethers.formatUnits(price, r.decimals)} at ${new Date(Number(ts) * 1000).toISOString()} (status ${status})`);
