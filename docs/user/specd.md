# specd — 起動と命令

specd はボードの上で動く分光計のサーバー。制御の口（TCP 51000、1 行 1 命令）で命令を受け、データの口（TCP 51001）で s45proto v2 の記録を送る。命令と応答の約束の正典は [`../spec/interface.md`](../spec/interface.md) の 5.・6.。ここは使い方。

## 起こす

```bash
ssh xilinx@<board>
cd ~/sam45-fine-<版>                # bit の版ごとのディレクトリ（install.md）
ls /dev/shm                       # 前の specd の残り（psm_*）があれば消す: sudo rm /dev/shm/psm_*（kill -9 で落としたときなど）
sudo -E $(which python3) specd.py --clkin 0 --ref 10 --bits bits.json
sudo -E $(which python3) specd.py --bits bits.json --clkin 0 --ref 10 --prefault --fast --fast-ring   # 2G-4・2G-1-Fast・2G-2・SpW8（--bit 2g-4 / 2g-1-fast / 2g-2 / spw8 か bits.json の default）
```

- `sudo -E $(which python3)`: pynq の venv の python3 を root で動かす。`sudo python3` だとシステムの python3 になり、`ModuleNotFoundError: No module named 'pynq'` で止まる
- `--clkin 0 --ref 10`: CLK_IN の 10 MHz を基準にする（既定の `stock` はボードの水晶）。45m と試験台はこれ
- `--bits bits.json`: LOAD で許す bit の一覧（[`install.md`](install.md)）。起こすときの bit は `--bit <名前>`（既定は bits.json の `default`）
- **2G-4・2G-1-Fast・2G-2・SpW8 は `--prefault --fast --fast-ring`**（2G-1-Fast・2G-2・SpW8 の係数は bit の ROM なので URAM の書き込みは無い。SpW8 は束ができたら C が SPEC の記録を溜まりへ直に書く）: SPEC の記録と束ねを C（`libs45fast.so`）で、リングの上から写さずに作る（`--prefault` は溜まりの全ページを起動時に触る）。無いと tint 20.48 ms が追いつかない。先にボードの準備（AXI_MAX_PIPELINE 0x0102・`build_fast.sh` で「CRC: 命令」、[`install.md`](install.md)）。起きるときに係数 URAM を書いて VERIFY する（ログに「係数 URAM」の行、CRC 0x891be197）。リングは 2G の既定の 64 MiB、LMX2594 の出力の強さは PWR 3（`ID` の `lmx_pwr`）
- 起きるまで数十秒（bit を載せ、RFDC と LMK/LMX を立て、1PPS を待つ）。ログに制御の口とデータの口を開いた行が出たら使える
- TP の較正ファイル（既定 `/etc/yatsugatake/tp_cal.json`、環境変数 `YATSUGATAKE_TP_CAL` か `--tp-cal`）が無い・別のボードのものなら、TP の dBm は出ない（dBFS は出る）。[`calibration.md`](calibration.md)
- 時刻の較正ファイル（既定 `/etc/yatsugatake/time_cal.json`、環境変数 `YATSUGATAKE_TIME_CAL`）が無い・別のボードのものなら、時刻は開発の値（暫定）で動く。`ID` の `tcal` が `board` / `provisional`（[`calibration.md`](calibration.md)）
- `--pps-tol-ns <ns>`: 時刻の照合で、錨からの PPS の数とスタンプの差に許すずれ（既定 ±2 ビート ≒ 7.8 ns）。一度外れると錨を打ち直す（`ANCHOR`。RUN の間はできない）まで時刻を答えない（`time_ok=0`）。PPS と 10 MHz の位相がケーブルの温度などでゆっくり漂う配線では、錨から何時間も経つと既定の許容を越える（45m で錨から 34893 発で −3 ビート、2026-11-12）。PPS の取りこぼし（1 秒 = 256,000,000 ビート）を捕まえるには µs 級の許容で足りる（例 `--pps-tol-ns 1000` = ±256 ビート）。1 秒ごとの間隔の判定（PL の ±1 ビート、DUMP_H の [1]）は変わらない
- `--log-status`: 制御の口の `STATUS`（答えが OK）と、それだけの接続の 接続・`BYE`・切断 もログに書く。既定では書かず、1 時間ごとに「書かなかった問い合わせ STATUS n 回」を 1 行書く（2026-12-10）。状態のページなどが毎秒問い合わせると、1 回ごとに 4 行になってログのほとんどを占め、`STATUS` の行は 160 字で切るので中身も残らない（45m のボードでは journal が上限に張り付き 8 日分しか残らなかった）。ほかの命令（`ID`・`BITS`・`LOAD`・`SET`・`ANCHOR`・`START`・`STOP` など）と ERR の答えは、既定でも今までどおり書く

その他の引数は `python3 specd.py -h`。`--buf-mb`（既定 256 MiB ≒ 38 秒ぶんの溜まり）・`--cpu`・`--rt` は試験で決めた値のまま使う。

## 命令

制御の口は**同時に 1 接続**。応答は `OK key=val …` か `ERR <理由>`。打ち方は [`client.md`](client.md)（specctl・s45client）。

| 命令 | 何をするか |
|---|---|
| `ID` | 自己記述（bit の種類と版、ADC・窓の数、記録の版、時刻の較正の印 `tcal`、ボードの印 `board`）。置いた bit が思ったものかをまず見る |
| `STATUS` | 今の状態（下の表） |
| `GET` / `GET CAL` | 今の設定 / 今の bit に当てている較正（時刻・TP） |
| `SET key=val …` | 設定。`tint`・`cfg`・窓ごとの `A0.if` `A0.ns` `A0.bw` `A0.shift` `A0.bundle`・全部の `all.shift` など（SAM45-Fine）。SAM45-Wide・2G-4・2G-1-Fast・2G-2・SpW8 のキーは下。**specd を起こし直すまで残る** |
| `ANCHOR` | 時刻の錨を取り直す（1PPS とビートの対応） |
| `START [at=<UTC>] [n=<ダンプ数>] [force=1]` | 取得を始める。`at` は ISO 8601 か unix 秒、`n` を省くと STOP まで。時刻を答えられないときは断る（`force=1` で時刻なしで取る） |
| `STOP` | 取得を止める |
| `SEND ON [from=oldest\|now]` / `SEND OFF` | データの口へ送る / 送らない |
| `CLEAR` | 溜まりを空にする |
| `SNAP adc=A [n=1] [every=20]` | ADC の生の波形を取る |
| `BITS` / `LOAD bit=<名前>` | 載せられる bit の一覧 / bit を載せ替える（bits.json にあるものだけ） |
| `BYE` | 接続を閉じる |
| `SHUTDOWN confirm=1` | specd を止める |

### SAM45-Wide の SET

SAM45-Wide は全帯域の FFT（32768 点）の ch を ADC ごとに B 個ずつ束ね、4096 ch の流れにする（[`../spec/interface.md`](../spec/interface.md) の 2.1・5.）。**キーは bit で違うので、`LOAD` の後は `ID` で bit を確かめてから SET する。**

| キー | 意味 |
|---|---|
| `A.b`（`all.b`） | 束ね B = 4（全帯域 2048 MHz・500 kHz、流れ 1 本）・2（1 GHz × 2・250 kHz）・1（512 MHz × 2・125 kHz）。ADC ごとに 1 つ（`A0.b` もコアに効く） |
| `A.shift`（`all.shift`） | SHIFT。ADC ごとに 1 つ |
| `A0.s0`・`A1.s0`（別名 `ch0`） | 流れの最初の ch（束ねた ch の番号）。ch → IF は (S0 + i + (B − 1)/(2B))·fs / N |
| `tint`・`fmt`・`cfg` | Fine と同じ |

例（M6 の判定の設定）: `SET tint=0.04096 fmt=f32 A.b=1 B.b=2 C.b=4 D.b=1 all.shift=7`。B 4 の ADC の流れ 1 は空（STATUS の `bund_r` で「-」）。

### 2G-4 の SET

2G-4 は 4 コアがそれぞれ全帯域の FFT（32768 ch・62.5 kHz）を出し、窓 A0〜D0 = コア 0〜3 の流れにする（[`../spec/interface.md`](../spec/interface.md) の 2.1・4.5・6.）。

| キー | 意味 |
|---|---|
| `A0.src`〜`D0.src` | コアの入力の ADC（A〜D か 0〜3）。4 コアに同じ ADC も可。次の WRST（START）で効く |
| `A0.shift`〜`D0.shift`（`all.shift`・`shift`） | SHIFT。コアごとに 1 つ |
| `tint`・`fmt`・`cfg` | Fine と同じ。ただし **tint は 20.48 ms 以上**（ネットワークの予算 30 MB/s。float32 の中身 4 × 32768 × 4 B / tint）。`SET tint=0.01024` は `ERR ARG … 51.2 MB/s …` で断る（試験で使うときだけ specd を `--net-budget-mbs 0` で起こす） |

既定は `A0.src=A B0.src=B C0.src=C D0.src=D shift=7 fmt=f32`・tint 40.96 ms。例（M6 の判定の設定）: `SET tint=0.02048 A0.src=A B0.src=B C0.src=C D0.src=D shift=7 fmt=f32`。PL のダンプは 10.24 ms で、tint はその倍数を specd が束ねる。

### 2G-1-Fast の SET

2G-1-Fast は 1 コアが全帯域の FFT（131072 ch・15.625 kHz）を出し、窓 A0 の 1 本の流れにする（A1〜D1 は `ERR`）。

| キー | 意味 |
|---|---|
| `src`（`A0.src`） | コアの入力の ADC（A〜D か 0〜3）。次の WRST（START）で効く |
| `shift`（`A0.shift`・`all.shift`） | SHIFT |
| `tint`・`fmt`・`cfg` | Fine と同じ。ただし **tint は 20.48 ms 以上**（float32 の中身 131072 × 4 B / tint。2G-4 と同じ量）。`SET tint=0.01024` は `ERR ARG … 51.2 MB/s …` で断る |

既定は `src=A shift=7 fmt=f32`・tint 40.96 ms。例（M6 の判定の設定）: `SET src=A shift=7 tint=0.02048 fmt=f32`。TP は FULL の TP（src の ADC）とコアの TP（ADC_A）の 2 本で、src が A なら 1 本。

### 2G-2 の SET

2G-2 は 2 コアがそれぞれ全帯域の FFT（65536 ch・31.25 kHz）を出し、窓 A0（コア 0）・B0（コア 1）の 2 本の流れにする（C0・D0・A1 など流れの無い窓と、窓を付けない `src` は `ERR`）。

| キー | 意味 |
|---|---|
| `A0.src`・`B0.src` | コアの入力の ADC（A〜D か 0〜3）。2 コアに同じ ADC も可。次の WRST（START）で効く |
| `A0.shift`・`B0.shift`・`all.shift`・`shift` | コアごとの SHIFT |
| `tint`・`fmt`・`cfg` | Fine と同じ。ただし **tint は 20.48 ms 以上**（float32 の中身 2 × 65536 × 4 B / tint。2G-4 と同じ量）。`SET tint=0.01024` は `ERR ARG … 51.2 MB/s …` で断る |

既定は `A0.src=A B0.src=B shift=7 fmt=f32`・tint 40.96 ms。例（M6 の判定の設定）: `SET A0.src=A B0.src=B shift=7 tint=0.02048 fmt=f32`。TP はコアごとに FULL の TP（src の ADC）とコアの TP（コアの ADC）で、同じ ADC の 2 本は 1 つの欄に混ぜない。SNAP はコア 0 の RAW の流れ。

### SpW8 の SET

SpW8 は 4 ADC × 窓 8 本。**窓のキー A0〜D7 は論理の窓**（ADC_A の窓 0〜7 …、[ADR 0028](../decisions/0028-spw-wrst-floor-and-logical-window-keys.md)）で、PL の流れの番号ではない。specd が SET のたびに 4 ADC とも窓の計画（`spwplan.py`）を作り、論理の窓を流れに割り当てる。

| キー | 意味 |
|---|---|
| `A0.if`・`A0.bw`（`A0.ns`） | 窓の IF の中心 [MHz]（ch の格子に丸める）と幅 128 / 64 / 32 / 16 / 8 MHz（`ns` は 1〜5 の別名） |
| `A0.on` | 1 使う / 0 使わない（使わない窓は計画に入れず、流れを止める） |
| `A0.shift`・`A.shift`・`all.shift`・`shift` | 窓ごと・ADC ごと・全部の SHIFT |
| `A0.coarse` | `auto`（計画の既定）/ `near`（近い粗い ch）/ `alt`（2 番目に近い粗い ch、幅 ≦ 64 MHz）。試験のために決め打つ口 |
| `tint`・`cfg` | Fine と同じ。`fmt` は `f32` だけ。束ねは全部の窓（`bundle` は無い）。**32 窓では tint 20.48 ms 以上**（`SET tint=0.01024` は `ERR ARG … 51.2 MB/s …`。16 窓なら 10.24 ms も可） |

- **計画できない組は組ごと断る**（`ERR ARG <ADC> の窓の組を計画できない …`。機関の幅の和・偶奇の組の頭・帯の外・使えない `alt` など）。断ったときは前の組のまま
- 既定は 4 ADC とも判定の組 plan2（IF:幅 `3900:128,3890:64,3890:64,3892:16,3891:8,3300:128,3290:32,2650:128`）・shift 4・tint 40.96 ms。例（M6 の判定の組 b5）: `SET tint=0.02048 coarse=auto A0.if=3584 A0.bw=128 A1.if=3584 A1.bw=64 …`（B〜D も同じ）
- SNAP は無い（RAW の流れが無い）
- 論理の窓と流れの対応は STATUS の `spw_map`

## STATUS の見方

| 鍵 | 意味 | 見るところ |
|---|---|---|
| `state` | IDLE・ARMED（at を待っている）・RUN・ERROR | |
| `time_ok` | 時刻を答えられるか（1PPS が来ていて錨がある） | **0 なら START は断られる**（下） |
| `pps_drift`・`pps_n`・`pps_tol` | 錨からの PPS の数（`pps_n`）とスタンプの差のずれ [ビート、1 ビート = 3.90625 ns]・照合の許容（±`pps_tol`、`--pps-tol-ns`）。錨が無ければ `-`。時刻を失った後も今のずれを出す | `\|pps_drift\|` が `pps_tol` を越えると `time_ok=0`。ゆっくり増えるなら PPS と 10 MHz の位相の漂い |
| `dumps`・`miss`・`kgap` | 出したダンプの数・取り損ね・番号の飛び | `miss`・`kgap` は 0 |
| `tp_dbfs`・`tp_dbm` | ADC ごとの TP | 入力レベル（[`wiring.md`](wiring.md)）。配線を変えたらまずここ |
| `tp_lost`・`tp_bad`・`tp_ovr`・`tp_jump`・`sat` | TP の欠け・異常・振り切れ・跳ね・飽和 | 0 が普通 |
| `loop_max_ms`・`loop_p99_ms` | 読み出しの 1 周の長さ | 読み出しの余裕 |
| `seq`・`drop`・`sent` | 記録の番号・捨てた数・送った数 | `drop` は 0 |
| `buf_used_mb` / `buf_cap_mb` | 溜まり | 受け側が止まると増える。満ちると捨てる（DROP） |
| `health`・`flags` | 健全性のビット | ビットの意味は [`../spec/interface.md`](../spec/interface.md) |
| `bund_r`（SAM45-Wide・2G-4・2G-1-Fast・2G-2） | 流れごとの束ねの見張り r | 1,048,576（2·G）。違えば束ねの区切りがずれている |
| `spw_map`（SpW8） | 論理の窓 → 流れ s（使わない窓は `-`） | SET した組の計画どおりか |
| `spw_hdrbad`・`spw_seqgap`・`spw_stray`・`spw_valbad`（SpW8） | 頭が計画と違って捨てたレコード・コアごとの SEQ の飛び・動いていない流れのレコード・中身に負か有限でない値があったダンプ | どれも 0 |
| `spw_c_scan_s`・`spw_c_one_s`・`spw_c_ev_s`・`spw_c_out`（SpW8） | 取得の C の道の時間（秒の累計）と、C が溜まりへ直に書いた SPEC の本数 | 時間の和 ÷ RUN の秒 が取得の CPU（tint 20.48 ms・32 窓で ≒ 34 %） |
| `pl_drop`・`pl_crc`・`pl_err`・`pl_peak` | PL のリングの落ち・CRC の不一致・異常・リングの山 | 0・0・0。2G-4 の `pl_peak` は 20.48 ms の運転で ≒ 3 MB、2G-1-Fast は ≒ 2 MB、2G-2 は ≒ 2.6 MB、SpW8 は ≒ 3.7 MB、リング 64 MiB を越えると落ちる |
| `send`・`data_client` | 送っているか・データの口の相手 | |

## 止める

```bash
python3 specctl.py --host <board> "SHUTDOWN confirm=1"    # 制御 PC から
```

ボードの上で Ctrl-C・`kill <PID>` でもよく、ssh が切れたときも specd は片付けてから止まる。`kill -9` で落としたときだけ `/dev/shm` に `psm_*` が残るので消す（次に起こすときに邪魔をする）。v1.0.0 の specd は普通に止めても残ることがある（既知の制限 3）

## 困ったとき

| 症状 | 見ること・すること |
|---|---|
| `START` が時刻で断られる（`time_ok=0`） | 1PPS が PPS Clk に来ているか（LPF を含めて）。来ていれば `ANCHOR`。時刻なしでよい試験なら `force=1`（記録の utc_ns は 0、健全性に印） |
| 起こした直後の最初の START がおかしい | specd を起こし直す（起こした直後の 1PPS の取り込みの異常が残っている。調べている途中） |
| `tp_dbfs` が思った値と違う | 配線とレベル（[`wiring.md`](wiring.md)）。分配器・ATT を替えていないか |
| `ERR BUSY` | 制御の口は 1 接続だけ。s45client を開いていないか。specctl に複数の命令をまとめて貼らず、1 行ずつ前が終わってから |
| 受け側を閉じた後の次の記録の頭に、前の RUN のダンプが入る | 受け側を閉じる前に `STOP` する（溜まりに残った分を specd が次の受け側に送る） |
| `buf_used_mb` が増え続ける | 受け側（specrecv）が止まっている・ACK が返っていない |
| 2G-4・2G-1-Fast・2G-2・SpW8 で `miss`・`pl_drop` が出る・`loop_max_ms` が tint を越え続ける | AXI_MAX_PIPELINE が 0x0102 か・`build_fast.sh` が「CRC: 命令」か・`--fast --fast-ring` で起こしたか（[`install.md`](install.md)）。1 周の内訳は specd を `--loop-log-ms 0.1` で起こし、ログを `python3 loopsum.py <ログ> --nwin 4`（2G-1-Fast は `--nwin 1`、2G-2 は `--nwin 2`。20.48 ms で 1 周の計 2G-4 ≒ 13 ms・2G-1-Fast ≒ 7 ms・2G-2 ≒ 9 ms）。SpW8 は `loopsum.py` が読めないので、STATUS の `spw_c_*` の和 ÷ `dumps` で 1 束の計（≒ 7 ms）を見る。空のリングから PS が ≒ 0.65 s 止まると落ちる |
| 2G-4 の `START` が係数 URAM で断られる | 係数 URAM の OK が落ちている（書き直し・VERIFY の途中）。specd を起こし直す（起きるときに書いて VERIFY する）。bit の隣に `g24_coef_lo.hex`・`g24_coef_hi.hex` があるか |
| 起こせない・`/dev/shm` が満ちる | 前の specd の残り `psm_*` を消す |
