# Seals

These SHA-256 hashes were computed on Nov 26, 2026 (21:18 UTC), before any Muse Ember call was made on the 200 evaluation motors. This file is the repository's first commit, so the commit date proves the keys existed, unchanged, before the scored run.

| File | What it is | SHA-256 |
|---|---|---|
| `eval/eval_keys_200.json` | Answer keys for 200 Baldor motors, taken from Baldor's own product data (read in a browser at human pace). Added to this repo only after the single scored run. | `cbf3bc009401b5606768457212e2b1633132d6eba869e29f80e6a35882bf390c` |
| `eval/eval_codes.json` | Which 200 motors: seeded random stratified sample (seed 20261126) over 1PH/3PH/DC, fractional to large HP, multi-speed, 50 Hz | `8eb8e9a1b27a51e48f0c69327cd56c6a7424cfca493c63273a1b3c28bbe66a3b` |
| Dev set keys (26 `*.json` files, concatenated as raw bytes in sorted file-name order) | Answer keys for the 26 Phase 0 dev motors. **Not held out**: used to tune the prompt and tools. Reported as dev numbers only. | `bf950c7c75ebe353f44dc4873b764529d4ec463dedc10784596b09c01381733b` |

## Rules
- The 200-key set is scored **once**, with the frozen pipeline. Failures stay in the results.
- Only `backlog eval-sealed` reads the sealed key file (kept outside this repo until the lock). It checks both hashes above, scores the full run's saved outputs once, writes `eval/sealed.lock`, and refuses to run if the lock exists. After the lock, `backlog register-load --sealed` may also read it, and `backlog baseline` reads the committed copy `eval/eval_keys_200.json` through `eval_sealed.committed_keys_after_lock` (both hashes checked, only for the run the lock names; Bhargavi, Nov 30).
- After the lock, the key file is committed here as `eval/eval_keys_200.json`, so anyone can check its SHA-256 against this seal.
- This file was first committed in `40c9059`, before any scored run. Later commits change wording only, never the hashes.

## Check it yourself
```
python -c "import hashlib,sys; print(hashlib.sha256(open(sys.argv[1],'rb').read()).hexdigest())" eval/eval_keys_200.json
python -c "import glob,hashlib; print(hashlib.sha256(b''.join(open(f,'rb').read() for f in sorted(glob.glob('DEV_DIR/*.json')))).hexdigest())"
```
