# Smart contracts and Web3

Use during an explicitly requested local source audit of on-chain contracts, cross-chain bridges, or signing software ([audit protocol](../protocol.md)). Each class lists where it lives in code, what proves it at `path:line`, the traps that make a candidate false, and the fix at the owning boundary ([remediation patterns](../../../orbyn-security-remediation/references/finding-patterns.md)).

## Signature domain separation and replay

- **Where it lives:** `EIP-712` domain separators, `permit`/meta-transaction verifiers, multi-sig threshold loops, and `ecrecover` wrappers.
- **Proof:** at `path:line`, a signed digest omits `block.chainid`, `address(this)`, a signer-scoped nonce, or expiry, reuses nonces across functions or chains, accepts `ecrecover` returning `address(0)` or unchecked `s`/`v` malleability, or lets duplicate signers satisfy a multi-sig threshold.
- **False-positive traps:**
  - The contract hashes a cached `EIP712` domain separator refreshed on chain-ID change, marks the signer's nonce consumed atomically, and enforces canonical `s` bounds and non-zero recovered addresses.
  - Threshold verification requires strictly ascending unique signer addresses (`signer > lastSigner`) checked against active signers.
  - Replay is blocked because the signed payload embeds a single-use action hash invalidated in storage before execution.
- **Fix:** bind every signature to `chainId`, verifying contract, action, expiry, and an atomically consumed nonce, reject `address(0)` and malleable `s` values, and deduplicate threshold signers.

## Vault accounting and rounding attacks

- **Where it lives:** ERC-4626 vaults, share mint/redeem math, fee/reward distributors, and internal balance ledgers (`totalAssets`, `convertToShares`).
- **Proof:** at `path:line`, share pricing reads `token.balanceOf(address(this))` instead of tracked accounting (allowing a first depositor or donor to inflate share value and round subsequent deposits to zero shares), divides before multiplying, skips decimal scaling, or rounds in favor of the caller on deposit/mint/withdraw/redeem.
- **False-positive traps:**
  - The vault uses virtual offset shares/assets (or dead initial shares), tracks deposited reserves internally so direct token transfers do not skew share price, and rounds down on deposit/redeem and up on mint/withdraw.
  - Multiply-before-divide (`mulDiv`) preserves full precision with explicit token-decimal normalization.
  - Zero-share mints or zero-asset withdrawals revert explicitly.
- **Fix:** price shares from internally tracked reserves or virtual offsets, multiply before dividing, round in favor of the vault on deposit, mint, withdraw, and redeem, and revert on zero-value conversions.

## Authorization and upgradeable proxy storage

- **Where it lives:** `onlyOwner`/role modifiers, `tx.origin` checks, `delegatecall` routers, UUPS/transparent proxy `initialize` functions, and storage-layout declarations.
- **Proof:** at `path:line`, authorization checks `tx.origin` instead of `msg.sender`, `delegatecall` targets a caller-controlled address, an implementation contract leaves `initialize()` uncalled or unprotected (`_disableInitializers()` missing), or an upgraded implementation shifts or collides with proxy storage slots.
- **False-positive traps:**
  - Implementation constructors invoke `_disableInitializers()`, `upgradeTo` is gated behind `onlyOwner`/timelock governance, and upgrades append only to namespaced (`ERC-7201`) or gap-reserved storage slots.
  - `delegatecall` targets are restricted to immutable or governance-allowlisted facet addresses.
  - `tx.origin == msg.sender` is used solely to detect EOAs for non-security UX telemetry and never for authority.
- **Fix:** authorize strictly on `msg.sender`, restrict `delegatecall` to governance-pinned targets, disable initializers in implementation constructors, and preserve slot order via storage namespaces.

## Reentrancy and external call handling

- **Where it lives:** native ETH transfers (`.call{value: ...}`), ERC-777/ERC-721/ERC-1155 callback hooks, flash-loan callbacks, low-level `.call`, and batch/push payout loops.
- **Proof:** at `path:line`, state updates or balance decrements occur *after* an external call or token hook (enabling single-function or cross-function reentrancy), a read-only `view` pricing function reads mutable pool state mid-callback while another contract consumes it (read-only reentrancy), an unchecked `.call` return value silently drops failed transfers, or an unbounded push loop lets one reverting recipient cause gas-griefing or revert blocking for all payouts.
- **False-positive traps:**
  - All state transitions finish before external calls (checks-effects-interactions) and a shared reentrancy lock guards mutators while cross-contract state views check that the lock is unset.
  - Token transfers use `SafeERC20` / checked return values, and payouts use pull-over-push withdrawal patterns.
  - External targets are verified immutable protocol contracts with zero untrusted hooks.
- **Fix:** apply checks-effects-interactions with reentrancy locks covering shared state views, check every low-level call or use `SafeERC20`, and switch push loops to pull withdrawals.

## Oracle, price, and cross-chain bridge finality

- **Where it lives:** AMM spot-reserve price lookups, Chainlink/Pyth feed consumers, governance voting-power reads, swap slippage checks, and cross-chain bridge relayer/proof verifiers.
- **Proof:** at `path:line`, collateral or swap valuation reads instantaneous AMM pool reserves manipulable via flash loans, omits Chainlink `updatedAt`/round-completeness/sequencer-uptime checks, uses current token balance for voting power instead of historical block snapshots, or a bridge handler processes messages before source-chain finality or without verifying source chain/emitter/replay protection.
- **False-positive traps:**
  - Pricing combines a manipulation-resistant TWAP or decentralized oracle with bounded `updatedAt` staleness, positive-price, and L2 sequencer-grace-period checks.
  - Governance snapshots power at proposal creation (`getPastVotes`), and swaps enforce caller-supplied `minAmountOut` and `deadline`.
  - Bridge receivers verify cryptographic proofs against finalized block roots, check registered `(sourceChainId, emitter)` pairs, and record `messageHash` as consumed before execution.
- **Fix:** replace spot reserves with bounded TWAP/oracle feeds enforcing freshness and slippage limits, snapshot voting power before proposals, and verify bridge origin, finality, and single consumption before execution.

## Wallet and transaction signing display

- **Where it lives:** hardware/software wallet transaction decoders, EIP-712 typed-data renderers, simulation previews, and confirmation prompts.
- **Proof:** at `path:line`, the confirmation UI summarizes caller-supplied metadata or stale decoded fields instead of parsing the exact serialized bytes fed to the signer, silently falls back to opaque hex blind-signing, or omits inner calls/approvals inside batched or multicall payloads.
- **False-positive traps:**
  - The decoder parses the exact byte buffer passed to the signing key, displays chain, target, spender, value, and every nested call, and refuses or explicitly warns on undecodable calldata.
  - Pre-sign simulation re-binds state hashes or warns clearly that on-chain state may shift before inclusion.
- **Fix:** derive every confirmation field directly from the exact bytes being signed, surface all batched targets and token approvals, and block silent blind-signing fallbacks.

## Source

Independently authored for read-only source review; reviewed for ideas from [cloudflare/security-audit-skill](https://github.com/cloudflare/security-audit-skill) (MIT).
