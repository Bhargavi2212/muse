# Cross-vendor keys: seal

Keys written independently by two Claude agents (not Ember; fresh context, PDFs only, no Ember output, blind to each other), both following KEYING_RULES.md; every difference between them was formatting (750/750 fields equal under the scoring rules; 729/750 with units ignored, 21 notation differences settled by rule; on WEG 00218ET3EBM56CFL-S keying rule (2) also cut 6 fields both keyers agreed on to the 60 Hz column; disagreements.md); 5 sheets the keyers agreed on under the scoring rules audited by a third agent, 0 errors (audit.json, 75 fields). Sealed by `backlog xvendor-seal` and committed and pushed **before** the cross-vendor run (CLAUDE.md §2.4/§2.5). `backlog eval-xvendor` verifies these hashes and scores once.

**SHA-256 of all 50 key files concatenated in file-name order:** `10ee3bc69f3202724f287ad76601bda2994cb29063775d5a60ffafba9ed7fb8a`

**SHA-256 of `eval/xvendor/manifest.csv`** (which sheets are keyed, their layout): `4909a1bfdcc3e5e614a75dcca1f9bd2b95f9d8be896f5a6205e11dda4e42cef2`

Keying rules, fixed before the run: (1) 50 Hz alternate ratings are excluded: 60 Hz values only. (2) WEG 00218ET3EBM56CFL-S: the 60 Hz column only; service factor not_printed (its 60 Hz cell is blank). (3) LS servo power is kept as the printed watts. (4) NEMA design = the letter only; phase as printed. The keyers' instructions: `eval/xvendor/KEYING_RULES.md` (hash below).

Scoring rules, fixed before the run: (1) Percent fields (efficiency, power factor): a key value of 1 or less is a fraction and is read x100, as Ember's own value is (a printed PF '0.80' is 80 %); a decimal comma ('0,80') is a decimal point. (2) A field marked not_printed is scored: Ember must leave it blank; any value there is wrong (as a '-' Baldor key value). (3) Phase in words matches its digit: 'Three Phase' / '3-PHASE' = 3, 'Single Phase' / 'SINGLE PHASE' = 1. (4) NEMA design 'Design B' = 'B' (also 'NEMA Design B', 'Design Code B', 'B (NEMA)'). Otherwise the Phase 0 strict scorer (score.match), unchanged.

Provenance, sealed with the keys:

| File | SHA-256 |
|---|---|
| `eval/xvendor/KEYING_RULES.md` | `bda5b88a009923d81bb9c056907db8301ca2eaad372502a708bb6f7b32da32f5` |
| `eval/xvendor/disagreements.md` | `fcdef75568327b2bc3aa29900c37bcb025f54ad9c10c55eb079283acdf7b7427` |
| `eval/xvendor/audit.json` | `13d49ecc6ea2859dafa17f847f0ff1f8404a600dcfb1dca9652bfc481f3316ef` |
| `eval/xvendor/keys_a/ (50 files; SHA-256 of their `name sha256` lines)` | `9edd9563927db516453d20e2a036d59fa1f7494e5745a4adc7a5373dfd2bac66` |
| `eval/xvendor/keys_b/ (50 files; SHA-256 of their `name sha256` lines)` | `638f7a4ab0d35040896de635728d9d3b7c82b6ca03c7eb6412ff3058d1e9b7cc` |

| File | SHA-256 |
|---|---|
| `eval/xvendor/keys/ad_template__0012SDSR41H-P.json` | `db04f2ea6c796335b953b504235e56b498ab3fe7040d4aabca3f98666b69485a` |
| `eval/xvendor/keys/ad_template__0054SDSR42A-P.json` | `5131c77ccc8b4b641f64c49a66f5211fb7d74878a7623b56533f13ca218af278` |
| `eval/xvendor/keys/ad_template__114317.00.json` | `e50bb5180ab3d39e50fa3a04a67c4b47fdc93f8f4bb545e29a723f09af445202` |
| `eval/xvendor/keys/ad_template__140822.00.json` | `2c605855cfd99ced1afd83e211480c720cb9843df3dfa415b2ab194371b36558` |
| `eval/xvendor/keys/ad_template__191207.00.json` | `504c1cf6bd39d4cc4e0f566a90429f968cf775d98fc3e6fb7a9a9d570e2f5016` |
| `eval/xvendor/keys/ad_template__APM-FEP09AMK-AD.json` | `46e0b2539c849fb1a5696d373abfaee179e91b25de3d0982b7b835d4c7117d0c` |
| `eval/xvendor/keys/ad_template__APMC-FBL02AYK-AD.json` | `02ffbbee977240cb4e1786c384d954862a0efbf1a37f9c1bdf6edc4c05576840` |
| `eval/xvendor/keys/ad_template__APMC-FBL02AYK2-AD.json` | `04e36701a2cb7b5c455b15176930b924df2f98fcd630026794fe3e10d9ed7df8` |
| `eval/xvendor/keys/ad_template__MTR2-P50-1AB18.json` | `3cf4ebbe43036fc2f8f7e0eb71f92cc436d3dd9b459d984e36ec530d0e48af1f` |
| `eval/xvendor/keys/ad_template__MTRP-001-3BD36.json` | `1cb70444d32cf4ba1eb63d3f57d105622c7b3d033cc85ba7e3d4032deea46920` |
| `eval/xvendor/keys/ad_template__MTSN-1P5-3BD18R.json` | `40be071547194d84620489650dc60f60caee59d30e62005102e8fd0b6f0e8228` |
| `eval/xvendor/keys/ad_template__Y366.json` | `0c4876457f2ed5caf64cde040d2378481c5e03dc50f80370e7b6b72b3b7bbe7f` |
| `eval/xvendor/keys/ad_template__Y535.json` | `571c172b053b5438d22b0830ca432408c38a2c57b7df66fb718d082d8fc92518` |
| `eval/xvendor/keys/ad_template__Y575.json` | `61e8440e69cf51f32eea79e264a638c01ee5389e42daf7145531165ca6ea633b` |
| `eval/xvendor/keys/ad_template__Y756SDSR41A-P.json` | `486facbc385008c7d2854ef539938e6cb737d2b53d311161ed2813ae671bf535` |
| `eval/xvendor/keys/teco__SUB_DJPP1_54.json` | `b8ec44a67f003f9d002db739b48eae7fa022fa4466c93118c93991dee94474cf` |
| `eval/xvendor/keys/teco__SUB_GH0_34C.json` | `d4a7cd86386d5fba30313eddf8043487be3ce7738791a4c7e352cb09f0834efd` |
| `eval/xvendor/keys/teco__SUB_GH0_36C.json` | `4d80a972514a74f5a36ce8a0b1a6add9a28059bfd1b7a797a83f439d3299b040` |
| `eval/xvendor/keys/teco__SUB_GP0014G.json` | `5b39c06c68e004a8c0492600d3a82f481a8d532c3dd5814e5f77b7fe66902aee` |
| `eval/xvendor/keys/teco__SUB_NP0054.json` | `4d6f5118401c1c1e7735178d18e413ff73564f255557a9d94ab85e0b110e3027` |
| `eval/xvendor/keys/teco__SUB_NP0104.json` | `d0361c6e95b2ea3b08d676bf0ef7c402372357c2a0aee5c54569a794b44157f1` |
| `eval/xvendor/keys/teco__SUB_S0_34.json` | `2f46defb8a9527c9292a982a5236ebd6762b2c19ec8972fb1cef589689bc8f3c` |
| `eval/xvendor/keys/teco__SUB_XP1004.json` | `47bf2055b668253a22a2f0bbe33432ca3c64c3fab16ad9636b81b091252bb83c` |
| `eval/xvendor/keys/weg__.2518ES1BW56C-S.json` | `dc43240785df22d95992d1dd6bcb75ecfdf16674726b14d75526eb3625c94f34` |
| `eval/xvendor/keys/weg__.2536ES1BW56C-S.json` | `263063c06a65476132b1d2f3a835ac8d6613d58fdc510169bad689613b6b7204` |
| `eval/xvendor/keys/weg__.2536ES3E56C-S.json` | `a50a24140fa3f950e65fc8058426a681f046c55df4f20d168ee8a02830d2996b` |
| `eval/xvendor/keys/weg__.3318ES1BW56CFL-S.json` | `ed5b5843231ddd34f0bb5ca27d5bd93b2bd961f587758b7c26f2455c2d9f515b` |
| `eval/xvendor/keys/weg__.3318ES3E56CFL-S.json` | `646e4a464617b795549701e08beae7d891b110e7666a0e769e0cba7ef673e598` |
| `eval/xvendor/keys/weg__.3318ES3EBMW56-S.json` | `c191d905bfaff34fa1664c0fd5d7a19f8b5a5bc7f572ab806fe06b35885d7f5b` |
| `eval/xvendor/keys/weg__.5018ES1BW56C-S.json` | `b68b147458fc0b3a3a0a93a26b4a27d75d2290e7e59a472327d18f3ff7590eba` |
| `eval/xvendor/keys/weg__.5018ES3E56-S.json` | `c70f0cf131dbd9e0e512427287fd721ec2a34f9cd72c41491af5c4409ec05dc8` |
| `eval/xvendor/keys/weg__.5018ES3E56C-S.json` | `d54d3be1931c0fc115fe94c628e43d34dc54d5984f0d9dc5871b3efa4a22b0cf` |
| `eval/xvendor/keys/weg__.5018NT3FVD56C-S.json` | `56615531b40d6617d72a3740bc239829285bc15b6e7aedc75af0295cbd4ad5c5` |
| `eval/xvendor/keys/weg__.5036ES1BW56C-S.json` | `0eec28e4b6dcb587e9988e51eda0108246b38558202cca7b55d451b8c4870863` |
| `eval/xvendor/keys/weg__.7518ES1B56CFL-S.json` | `883b3a545ded2e121b8d319ce80f6693ca88ee832f6e3e72f60d46e46ff2d928` |
| `eval/xvendor/keys/weg__.7518ES3EBMW56-S.json` | `fae094e712eb299a2811312f7707ebfd3649b870389e7f424365c06c39afda14` |
| `eval/xvendor/keys/weg__.7518NT3FVD56C-S.json` | `995ea0294836809a7314675f02cdf985e61319359c3eba2df0abb35b21bc4258` |
| `eval/xvendor/keys/weg__.7536ES1B56C-S.json` | `a8ef3a367a76bb44a85a4bfcd42298fdfd4492e2648670d13298f70e02b235c1` |
| `eval/xvendor/keys/weg__.7536ES3E56CFL-S.json` | `e7acf0cabcadd0469594086074f911c4754bcdbd1a774ca3a8ce04501dce6ff2` |
| `eval/xvendor/keys/weg__00118ES1B56C-S.json` | `365c9a3bf529626163a207e7a428cbb9bae4761287d8afc854d076af7c3f104d` |
| `eval/xvendor/keys/weg__00136ES1B56C-S.json` | `6c4ad788c065c0e8f077795883201a0ebd1bccab883f852c26e1d00bbcd2cd98` |
| `eval/xvendor/keys/weg__00136ET3EW56CFL-S.json` | `8e6850928ea9c30c4f24dc419f5057e14ce1740245e67d2cb18469489db14966` |
| `eval/xvendor/keys/weg__00158ES1B56C-S.json` | `1d62d793fc36875486751a020be038eed37f24e76ac30c71638c17782bb0503f` |
| `eval/xvendor/keys/weg__00158ET3E145TC-S.json` | `993b576ab55311534d0869e84d2cc2125b4c6256deea5f3f834830aea7eca952` |
| `eval/xvendor/keys/weg__00158ET3EBM56CFL-S.json` | `a95249f5e1ec01b2e065c9c2023559ba43d7352afbffa3669af12929689319f4` |
| `eval/xvendor/keys/weg__00218ES1B145TC-S.json` | `74dede11523d495f7681f80c83f7657e8387ac0932c4ec4d23802e5c3facbe92` |
| `eval/xvendor/keys/weg__00218ET3E145TC-S.json` | `05fce2380efa0c45f5dc30627ad2e63155b8c6db674c836c7ef08fe6b4904d7a` |
| `eval/xvendor/keys/weg__00218ET3E56CFL-S.json` | `d2b614c139a4d3936160049b7f59429cae0a4998b1e3cef448284da648d1bae3` |
| `eval/xvendor/keys/weg__00218ET3EBM56CFL-S.json` | `18f83766d1dd2e260b7d030317b5f21b70452d75f0ec51cd982a788d528f225d` |
| `eval/xvendor/keys/weg__00236ES1B56C-S.json` | `c028afaf3b3f8dec5dc15c1e348180fb4f9d1d18682db91a747b4543f29b3a4c` |
