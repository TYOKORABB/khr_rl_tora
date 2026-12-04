// 12/4 のゼミの付録（数式）だけのスライド（2026-12-04）。本編（make_seminar_20261204_deck.js）とは別のファイルに書き出す。
//
// 本人「付録に、各種数式を追加したい。独立させて、付録だけのスライドを作成して。後からこっちで合成するわ。」
// → 本編の付録 A1〜A8 に続けて A9〜A18。大きさ（16:9、13.333 × 7.5 in）・白い背景・文字（Yu Gothic）・色・題の位置は本編と同じ。
// 式は make_seminar_20261204_formulas.py が作った画像（Computer Modern）、日本語の説明はスライドの文字（編集できる）。
// 式の中身と数値の出典は make_seminar_20261204_formulas.py の各行のコメント（プログラムと logs/<exp>/cfgs.pkl で確かめた）。
//
//   python docs/tools/make_seminar_20261204_formulas.py        # 式の画像（先に 1 回）
//   NODE_PATH=<pptxgenjs のある node_modules> node docs/tools/make_seminar_20261204_formulas.js
//   → media/videos/seminar_20261204/ゼミ_20261204_付録_数式.pptx（git に入れない）

const path = require("path");
const fs = require("fs");
const pptxgen = require("pptxgenjs");
const JSZip = require("jszip");

const ROOT = path.resolve(__dirname, "..", "..");
const FDIR = path.join(ROOT, "media/videos/seminar_20261204/formulas");
const OUT = path.join(ROOT, "media/videos/seminar_20261204/ゼミ_20261204_付録_数式.pptx");
const MAN = JSON.parse(fs.readFileSync(path.join(FDIR, "manifest.json"), "utf8"));

const INK = "000000", SUB = "404040", NAVY = "1F3864", RED = "C00000", BLUE = "2E75B6", GRAY = "7F7F7F", LINE = "BFBFBF";
const PALE = "DEEAF6";
const FONT = "Yu Gothic";

const pres = new pptxgen();
pres.layout = "LAYOUT_WIDE"; // 13.333 × 7.5 in（本編と同じ）
pres.title = "12/4 ゼミ 付録（数式）";
pres.theme = { headFontFace: FONT, bodyFontFace: FONT };
const W = 13.333, M = 0.6, CW = W - 2 * M;

pres.defineSlideMaster({
  title: "CONTENT",
  background: { color: "FFFFFF" },
  objects: [
    { placeholder: { options: { name: "title", type: "title", x: M, y: 0.3, w: CW, h: 0.7, fontFace: FONT, fontSize: 28, bold: true,
      color: NAVY, align: "left", valign: "middle", margin: 0, lang: "ja-JP" }, text: "" } },
  ],
  slideNumber: { x: W - M - 0.8, y: 7.05, w: 0.8, h: 0.3, fontFace: FONT, fontSize: 12, color: GRAY, align: "right" },
});

// ---- 道具（本編と同じ書き方） ----
const T = (o) => Object.assign({ fontFace: FONT, lang: "ja-JP", isTextBox: true, margin: 0, color: INK, fontSize: 14, valign: "top" }, o);
// 「_x」「_{xy}」を下付き、「^x」「^{xy}」を上付きの文字にする（記号の説明を q_k や q^{obs} と書けるように）
function rich(str, base = {}) {
  const runs = [];
  let buf = "", i = 0;
  const push = (t, o) => { if (t) runs.push({ text: t, options: Object.assign({}, base, o) }); };
  while (i < str.length) {
    const ch = str[i];
    if ((ch === "_" || ch === "^") && i + 1 < str.length) {
      push(buf, {}); buf = "";
      let t;
      if (str[i + 1] === "{") { const j = str.indexOf("}", i + 2); t = str.slice(i + 2, j); i = j + 1; }
      else { t = String.fromCodePoint(str.codePointAt(i + 1)); i += 1 + t.length; }
      push(t, ch === "_" ? { subscript: true } : { superscript: true });
    } else { buf += ch; i++; }
  }
  push(buf, {});
  return runs;
}
function richRuns(x) {
  if (typeof x === "string") return rich(x);
  const out = [];
  for (const r of x) {
    const { breakLine, ...o } = r.options || {};
    const ps = rich(r.text, o);
    if (breakLine && ps.length) ps[ps.length - 1].options.breakLine = true;
    out.push(...ps);
  }
  return out;
}
function text(s, str, o) { s.addText(richRuns(str), T(o)); }
// 表のセルの文字も同じ書き方にする
const cells = (rows) => rows.map((row) => row.map((c) => (typeof c === "string" ? { text: rich(c) }
  : (typeof c.text === "string" ? { text: rich(c.text), options: c.options } : c))));
// 文字の行数の見積もり（全角 1、半角 0.55 文字分）
function nLines(str, w, fs) {
  let u = 0;
  for (const ch of str.replace(/[_^]\{?/g, "").replace(/\}/g, "")) u += ch.charCodeAt(0) < 0x2000 ? 0.6 : 1.0;
  return Math.max(1, Math.ceil(u * fs / 72 / (w * 0.92)));
}
function slide(title) {
  const s = pres.addSlide({ masterName: "CONTENT", sectionTitle: "付録（数式）" });
  s.addText(title, { placeholder: "title" });
  return s;
}
function hline(s, x, y, w, color = LINE) { s.addShape(pres.shapes.LINE, { x, y, w, h: 0, line: { color, width: 0.75 } }); }
// 式の画像を、作ったときの文字の大きさ × k で置く。valign: "mid" なら y を中心に置く。戻り値は置いた幅と高さ
function eq(s, key, x, y, o = {}) {
  const m = MAN[key];
  if (!m) throw new Error("式がない: " + key);
  let k = o.k || 1;
  if (o.maxW && m.w * k > o.maxW) k = o.maxW / m.w;
  const w = m.w * k, h = m.h * k;
  const yy = o.mid ? y - h / 2 : y;
  s.addImage({ path: path.join(FDIR, m.file), x, y: yy, w, h, altText: key });
  return { w, h };
}
const eqH = (key, k = 1) => MAN[key].h * k;
// 記号の説明（右の欄）。項目は文字列か [式のキー, 説明]（式の画像の下に説明）
function notes(s, items, x, y, w, o = {}) {
  const fs0 = o.fontSize || 13, k = o.k || 0.85, lh = fs0 / 72 * 1.5, gap = 0.08;
  text(s, o.head || "記号", { x, y, w, h: 0.32, fontSize: 14, bold: true, color: NAVY });
  y += 0.4;
  // 続く文字列は 1 つの文字枠に段落として入れる（行の折り返しは PowerPoint に任せる）。式の画像の前後で枠を分ける
  let buf = [];
  const flush = () => {
    if (!buf.length) return;
    const h = buf.reduce((a, t) => a + nLines(t, w, fs0) * lh + gap, 0);
    text(s, buf.map((t, i) => ({ text: t, options: { breakLine: i < buf.length - 1 } })), { x, y, w, h, fontSize: fs0, color: SUB, paraSpaceAfter: 4 });
    y += h;
    buf = [];
  };
  for (const it of items) {
    if (Array.isArray(it)) {
      flush();
      const r = eq(s, it[0], x, y, { k, maxW: w });
      y += r.h + 0.04;
      if (it[1]) buf.push(it[1]);
    } else buf.push(it);
  }
  flush();
  return y;
}
// 報酬の表: 列は [区分, 項目, 式, 重み]。行は { g: 区分（最初の行だけ書く）, n: 項目, f: 式のキー, w: 重み }
function rewardTable(s, rows, o) {
  const x0 = o.x, colG = o.colG || 0, colN = o.colN, colF = o.colF, colW = 0.85, k = o.k || 1;
  const x1 = x0 + colG, x2 = x1 + colN, x3 = x2 + colF, wAll = colG + colN + colF + colW;
  let y = o.y;
  // 見出し
  s.addShape(pres.shapes.RECTANGLE, { x: x0, y, w: wAll, h: 0.36, fill: { color: NAVY }, line: { color: NAVY } });
  const hd = { y, h: 0.36, fontSize: 13, bold: true, color: "FFFFFF", valign: "middle" };
  if (colG) text(s, "区分", Object.assign({ x: x0 + 0.08, w: colG - 0.1 }, hd));
  text(s, "項目", Object.assign({ x: x1 + 0.08, w: colN - 0.1 }, hd));
  text(s, "式（報酬項目 r_k）", Object.assign({ x: x2 + 0.08, w: colF - 0.1 }, hd));
  text(s, "重み w_k", Object.assign({ x: x3, w: colW - 0.08, align: "right" }, hd));
  y += 0.36;
  for (const r of rows) {
    const h = Math.max(o.minH || 0.46, eqH(r.f, k) + 0.12);
    if (r.g !== undefined && colG) {
      hline(s, x0, y, wAll, GRAY);
      text(s, r.g, { x: x0 + 0.08, y: y + 0.06, w: colG - 0.12, h: 0.6, fontSize: 12, bold: true, color: NAVY });
    } else hline(s, x1, y, wAll - colG);
    text(s, r.n, { x: x1 + 0.08, y, w: colN - 0.12, h, fontSize: 13, valign: "middle" });
    eq(s, r.f, x2 + 0.08, y + h / 2, { k, mid: true, maxW: colF - 0.16 });
    text(s, r.w, { x: x3, y, w: colW - 0.08, h, fontSize: 14, bold: true, align: "right", valign: "middle", color: r.w.startsWith("−") ? RED : INK });
    y += h;
  }
  hline(s, x0, y, wAll, GRAY);
  return y;
}
// 式の行: 左に名前、右に式（とその下の補足の式）
function eqRows(s, rows, o) {
  let y = o.y;
  for (const r of rows) {
    const keys = Array.isArray(r.f) ? r.f : [r.f];
    const hs = keys.map((kk) => eqH(kk, o.k || 1));
    const h = Math.max(o.minH || 0.5, hs.reduce((a, b) => a + b, 0) + 0.08 * (keys.length - 1) + 0.16);
    text(s, r.n, { x: o.x, y, w: o.colN - 0.1, h, fontSize: o.fontSize || 14, bold: true, color: NAVY, valign: "middle" });
    let yy = y + (h - (hs.reduce((a, b) => a + b, 0) + 0.08 * (keys.length - 1))) / 2;
    keys.forEach((kk, i) => { eq(s, kk, o.x + o.colN, yy, { k: o.k || 1, maxW: o.maxW }); yy += hs[i] + 0.08; });
    if (r.note) text(s, r.note, { x: o.noteX, y, w: o.noteW, h, fontSize: 13, color: SUB, valign: "middle" });
    if (o.lines !== false) hline(s, o.x, y + h, o.lineW || CW);
    y += h;
  }
  return y;
}
// 表（本編の付録と同じ形）
const tableOpts = (o) => Object.assign({ x: M, y: 1.25, w: CW, fontFace: FONT, fontSize: 13, color: INK, border: { type: "solid", pt: 0.75, color: "A6A6A6" },
  fill: { color: "FFFFFF" }, rowH: 0.36, valign: "middle", lang: "ja-JP", margin: [0.03, 0.08, 0.03, 0.08] }, o);
const H = (t) => ({ text: t, options: { bold: true, color: "FFFFFF", fill: { color: NAVY } } });
const Bd = (t) => ({ text: t, options: { bold: true } });
const G = (t, n) => ({ text: t, options: { colspan: n, bold: true, color: NAVY, fill: { color: PALE } } });

pres.addSection({ title: "付録（数式）" });

// =====================================================================================================
// A9 記号と制御（四脚歩行）
// =====================================================================================================
{
  const s = slide("A9 四脚歩行の制御と記号の式");
  eqRows(s, [
    { n: "目標関節角", f: "w_tgt", note: "a：行動（22次元）、q*：公称姿勢、δ：関節オフセット（個体差）。行動は1周期（20 ms）遅れて反映" },
    { n: "トルク（PD制御）", f: "w_pd", note: "制御周期Δt＝0.02 s（50 Hz）。トルクは関節ごとの仕様の上限まで" },
    { n: "進行方向の座標系", f: "w_loco", note: "上付きb：胴体座標系（実機のIMUと同じ、観測に使う）。R_0：公称姿勢の回転（y軸まわり90°）。速度と傾きの報酬はこの座標系で計算" },
    { n: "累積ヨー角誤差", f: "w_head", note: "c_ω：旋回の指令、ω_z：ヨー角速度。古い誤差は少しずつ忘れる（時定数 Δt ÷ 0.002＝10秒）。観測にも入れる" },
    { n: "歩容の位相", f: ["w_phase", "w_phase2"], note: "o_i：左前・右前・左後・右後のずれ（トロット）。φ_i＜0.55で立脚、φ_i≧0.55で遊脚（s_i＝1）" },
    { n: "指令", f: "w_cmd", note: "単位はm/s・rad/s。4秒ごとに一様乱数で引き直す（エピソードは20秒）" },
  ], { x: M, y: 1.25, colN: 2.25, maxW: 5.6, noteX: M + 8.0, noteW: CW - 8.0, k: 0.92, minH: 0.86 });
}

// =====================================================================================================
// A10・A11 四脚歩行の報酬
// =====================================================================================================
{
  const s = slide("A10 四脚歩行の報酬の式（1）指令への追従・歩容の形成");
  eq(s, "r_total", M, 1.18, { k: 0.9 });
  text(s, "重み w_k が正の項目は報酬、負の項目はペナルティ。18項目のうち8項目（残りはA11）", { x: M + 4.2, y: 1.18, w: CW - 4.2, h: 0.4, fontSize: 14, color: SUB, valign: "middle" });
  rewardTable(s, [
    { g: "指令への追従", n: "並進速度の追従", f: "r_lin", w: "+5.0" },
    { n: "旋回の追従", f: "r_ang", w: "+1.0" },
    { n: "速度追従誤差", f: "r_drift", w: "−10" },
    { n: "累積ヨー角誤差", f: "r_head", w: "−10" },
    { g: "生存", n: "生存", f: "r_alive", w: "+0.5" },
    { g: "歩容の形成", n: "足上げ", f: "r_clear", w: "+1.0" },
    { n: "遊脚の膝の曲げ", f: "r_knee", w: "+1.8" },
    { n: "位相どおりの接地", f: "r_gait", w: "+0.18" },
  ], { x: M, y: 1.75, colG: 1.55, colN: 1.95, colF: 4.6, k: 0.9, minH: 0.5 });
  notes(s, [
    "v, ω：進行方向の座標系での胴体の速度・角速度。c：指令、e_t：累積ヨー角誤差（A9）",
    "s_i：遊脚なら1、立脚なら0（位相で決まる）。i：4本の脚",
    "z_i：足の高さ。z_i^0：最初の周期（四脚の公称姿勢で接地）の足の高さ",
    "h_i^{tgt}：前脚0.012 m、後脚0.020 m",
    "k：後脚の膝（2関節）、q_k：膝の関節角",
    ["r_knee_ema", "q̄_k：膝角の平均。立脚中だけ更新するので、膝を一定の角度で固定すると0になる"],
    "c_i：足が接地していれば1（鉛直方向の接触力＞1 N）",
  ], M + 9.2, 1.75, CW - 9.2, { fontSize: 12 });
}
{
  const s = slide("A11 四脚歩行の報酬の式（2）姿勢の維持・トルク・動きの滑らかさ");
  rewardTable(s, [
    { g: "姿勢の維持", n: "胴体の傾き", f: "r_ori", w: "−5.0" },
    { n: "足裏の水平", f: "r_feet", w: "−4.5" },
    { n: "胴体の高さ", f: "r_h", w: "−3.0" },
    { n: "ロール・ピッチ角速度", f: "r_wxy", w: "−0.2" },
    { n: "上下方向の速度", f: "r_vz", w: "−0.1" },
    { g: "トルク", n: "トルク上限", f: "r_tlim", w: "−12" },
    { n: "トルクの二乗和", f: "r_tau", w: "−0.0005" },
    { g: "動きの滑らかさ", n: "行動の変化", f: "r_rate", w: "−0.02" },
    { n: "行動の2階差分", f: "r_jerk", w: "−0.01" },
    { n: "関節速度", f: "r_dq", w: "−0.001" },
  ], { x: M, y: 1.25, colG: 1.55, colN: 2.2, colF: 4.35, k: 0.9, minH: 0.46 });
  notes(s, [
    "g：重力方向の単位ベクトル（進行方向の座標系）。公称姿勢の傾きのとき (0, 0, −1)",
    "n_k：後脚の足裏の法線（ワールド座標）。足裏が水平なら (0, 0, 1)",
    "m_k：接地中、または着地直前（φ≧0.8）なら1。遊脚の途中は対象外",
    "z：胴体の高さ、z^{tgt}＝0.1946 m（公称姿勢の高さ）",
    "ω, v：進行方向の座標系での胴体の角速度・速度",
    "τ_j：関節トルク、τ_j^{max}：関節ごとのトルクの仕様。0.6τ_j^{max}を超えた分だけを罰する",
    "a_t：行動（22次元）、q̇：関節速度（22次元）",
  ], M + 9.25, 1.25, CW - 9.25);
}

// =====================================================================================================
// A12 評価指標と 2σ
// =====================================================================================================
{
  const s = slide("A12 評価指標と2σの判定の式");
  text(s, [
    { text: "測定の条件：", options: { bold: true, color: NAVY } },
    { text: "指令は前進0.3 m/s で固定、128体、12秒のうち最初の2秒を除く10秒（T＝10 s）。ドメインランダム化と観測ノイズはなし、測定3回の平均。個体差（関節オフセット）のあり・なしの2条件" },
  ], { x: M, y: 1.2, w: CW, h: 0.62, fontSize: 14 });
  const y = eqRows(s, [
    { n: "進行方向", f: "e_head", note: "p_k：測定開始からk周期目の胴体の水平位置。開始1秒後の向きを進行方向hとし、h⊥はhに直交する向き" },
    { n: "前進速度", f: "e_speed", note: "p_N：最後の位置。進行方向に進んだ距離 ÷ 時間 [m/s]" },
    { n: "横方向ドリフト率", f: "e_drift", note: "進んだ距離に対する、直交方向のずれの割合 [%]" },
    { n: "トルクの99%点", f: "e_p99", note: "P99：全関節・全時刻・全個体の|τ|/τ^{max}を並べた99パーセンタイル [%]" },
    { n: "シード間のばらつき", f: "e_sigma", note: "x_s：同じ設定（v23）をシード1〜4で学習した方策の指標の値（母標準偏差）" },
    { n: "判定", f: "e_judge", note: "x̄_A, x̄_B：比べる2つの版の値（各3シードの平均）。超えたときだけ改善・悪化とし、超えないときは区別できないとする" },
  ], { x: M, y: 1.9, colN: 2.4, maxW: 4.4, noteX: M + 6.9, noteW: CW - 6.9, k: 0.9, minH: 0.66 });
  text(s, [
    { text: "2σの値（個体差ありの条件）：", options: { bold: true, color: NAVY } },
    { text: "前進速度0.0093 m/s（約0.01）、横方向ドリフト率4.4 pt、トルクの99%点1.7 pt" },
  ], { x: M, y: y + 0.12, w: CW, h: 0.4, fontSize: 14 });
}

// =====================================================================================================
// A13 起き上がりの目標関節角とトルク
// =====================================================================================================
{
  const s = slide("A13 起き上がりの目標関節角とトルクの式");
  const y = eqRows(s, [
    { n: "① 行動の制限", f: "g_clip" },
    { n: "② 公称姿勢まわりの写像", f: ["g_map", "g_s"] },
    { n: "③ 変化の速さの制限", f: "g_rate" },
    { n: "④ 可動域の制限", f: "g_lim" },
    { n: "⑤ 目標関節角の範囲", f: "g_gap" },
    { n: "⑥ トルク（PD制御）", f: "g_pd" },
  ], { x: M, y: 1.22, colN: 2.65, maxW: 5.6, k: 0.9, minH: 0.62, lineW: 8.4 });
  text(s, "⑤のあと④をもう一度行う。①〜⑤を毎周期（20 ms）行い、⑥は1周期前の目標関節角を使う（1周期の遅れ）", { x: M, y: y + 0.08, w: 8.4, h: 0.5, fontSize: 13, color: SUB });
  notes(s, [
    "q*：四脚の公称姿勢、q^{lo}, q^{hi}：可動域の下限・上限、m＝0.03 rad（可動域の余裕）",
    "s^+, s^-：行動±1で動ける幅（最大1.2 rad）。公称姿勢から可動域の端までの距離が左右で違うため、正と負で分ける",
    "Δ＝0.03 rad（1周期あたり。1.5 rad/s）",
    "d＝0.08 rad（目標関節角の範囲）、q^{obs}：直前に観測した関節角",
    "K_{p,j}：関節ごと・エピソードごとに一様乱数 U(4, 9)、K_d＝0.5",
    "δ_j：関節オフセット U(−0.02, 0.02) rad。トルクの上限は仕様の90%",
  ], M + 8.75, 1.22, CW - 8.75);
  // 下の枠: 動けない関節で出せるトルク
  const by = Math.max(y + 0.62, 5.7), bw = 8.4;
  s.addShape(pres.shapes.RECTANGLE, { x: M, y: by, w: bw, h: 1.15, fill: { color: "FFFFFF" }, line: { color: NAVY, width: 1 } });
  text(s, "床に押さえられて動けない関節（q ≈ q^{obs}）で出せるトルク", { x: M + 0.15, y: by + 0.08, w: bw - 0.3, h: 0.35, fontSize: 14, bold: true, color: NAVY });
  eq(s, "g_max", M + 0.2, by + 0.75, { k: 0.95, mid: true });
  text(s, "例：K_p＝7 のとき、d＝0.05 rad で0.35 N·m、d＝0.08 rad で0.56 N·m（1.6倍）。剛性が低い条件ほど、範囲 d が出せるトルクを決める",
    { x: M + 2.2, y: by + 0.45, w: bw - 2.35, h: 0.62, fontSize: 13, valign: "middle" });
}

// =====================================================================================================
// A14 起き上がりの報酬
// =====================================================================================================
{
  const s = slide("A14 起き上がりの報酬の式（10項目）");
  rewardTable(s, [
    { g: "① 胸を下に向ける", n: "胸の向き", f: "gr_up", w: "+1.0" },
    { g: "② 胴体を持ち上げる", n: "高さ", f: "gr_h", w: "+2.0" },
    { g: "③ 四脚の姿勢で静止する", n: "姿勢", f: "gr_pose", w: "+2.0" },
    { n: "成功", f: "gr_succ", w: "+3.0" },
    { g: "不適切な動作の抑制と機体の保護", n: "接地部位", f: "gr_contact", w: "−1.0" },
    { n: "トルク上限", f: "gr_tlim", w: "−10" },
    { n: "可動域の端", f: "gr_lim", w: "−5.0" },
    { n: "関節速度の上限", f: "gr_dq", w: "−0.5" },
    { n: "起立後の揺れ", f: "gr_smooth", w: "−2.0" },
    { n: "行動の変化", f: "r_rate", w: "−0.005" },
  ], { x: M, y: 1.2, colG: 1.75, colN: 1.6, colF: 5.0, k: 0.8, minH: 0.44 });
  notes(s, [
    ["u_def", "u：重力方向の単位ベクトルを胴体座標系で表したときの、胸の法線方向の成分。四脚の姿勢1、横向き0、仰向け−1"],
    ["h_hat", "ĥ_b, ĥ_c：胴体・胸の高さ（うつ伏せ0、四脚の姿勢1）。h_b：胴体の高さ [m]"],
    ["sig", "u がしきい値を超えると項目が効き始める"],
    ["e_bar", null],
    "θ：0.85（u＜0.7、胸が下を向くまで）、0.6（u≧0.7）",
    "S_t, S^0_t：成功条件（A15）。N_c：手足の先端以外で床に接している部位の数",
  ], M + 9.45, 1.2, CW - 9.45, { k: 0.8, fontSize: 12 });
}

// =====================================================================================================
// A15 成功判定・カリキュラム・左右反転
// =====================================================================================================
{
  const s = slide("A15 起き上がりの成功判定・カリキュラム・左右反転");
  text(s, "成功判定", { x: M, y: 1.2, w: 4, h: 0.36, fontSize: 18, bold: true, color: NAVY });
  eq(s, "s_stand", M + 0.1, 1.68, { k: 1.0 });
  eq(s, "s_succ", M + 0.1, 2.2, { k: 1.0 });
  text(s, "S^0_t：立っている（角速度を除く条件）。S_t＝1 が50周期（1.0秒）続けば成功（エピソードは8秒）", { x: M + 3.4, y: 2.17, w: CW - 3.4, h: 0.4, fontSize: 13, color: SUB, valign: "middle" });
  eq(s, "s_angle", M + 0.1, 2.72, { k: 1.0 });
  text(s, "θ：胸の法線と鉛直下向きのなす角。関節角は公称姿勢から0.3 rad以内、h_b：胴体の高さ [m]、ω：胴体の角速度 [rad/s]", { x: M + 3.4, y: 2.68, w: CW - 3.4, h: 0.4, fontSize: 13, color: SUB, valign: "middle" });
  hline(s, M, 3.25, CW, GRAY);

  const lw = 6.1;
  text(s, "カリキュラム", { x: M, y: 3.4, w: lw, h: 0.36, fontSize: 18, bold: true, color: NAVY });
  s.addTable(cells([[H("段階"), H("初期状態（u_0：最初の u）")],
    [Bd("L0"), "四脚の公称姿勢の近く"], [Bd("L1"), "倒れた姿勢のうち u_0≧0.9（ほぼうつ伏せ）"], [Bd("L2"), "u_0≧0.5"],
    [Bd("L3"), "倒れた姿勢すべて＋歩行中の転倒（半数は脱力して倒れた u_0＜0.5 の姿勢）"]]),
    tableOpts({ x: M, y: 3.82, w: lw, colW: [0.7, lw - 0.7], rowH: 0.34, fontSize: 12.5 }));
  text(s, [
    { text: "昇格：", options: { bold: true } }, { text: "現在の段階の直近2000エピソードで、最後の1秒が S^0_t＝1 の割合が75%以上（前回の昇格から200イテレーション以上）", options: { breakLine: true } },
    { text: "配分：", options: { bold: true } }, { text: "現在の段階70%、L0 15%、合格した段階15%" },
  ], { x: M, y: 5.98, w: lw, h: 0.95, fontSize: 12.5, paraSpaceAfter: 3 });

  const rx = M + lw + 0.4, rw = CW - lw - 0.4;
  text(s, "左右反転（データ拡張）", { x: rx, y: 3.4, w: rw, h: 0.36, fontSize: 18, bold: true, color: NAVY });
  let y = 3.88;
  eq(s, "m_vec", rx, y, { k: 0.95 });
  text(s, "重力方向・速度（胴体座標系。x：胸の法線、y：左、z：頭側）", { x: rx + 2.55, y: y - 0.04, w: rw - 2.55, h: 0.5, fontSize: 12.5, color: SUB, valign: "middle" });
  y += 0.55;
  eq(s, "m_ang", rx, y, { k: 0.95 });
  text(s, "角速度（回転の向きを表すベクトル）", { x: rx + 3.5, y: y - 0.04, w: rw - 3.5, h: 0.5, fontSize: 12.5, color: SUB, valign: "middle" });
  y += 0.55;
  text(s, "関節と行動：左右を入れ替え、ロール・ヨーは符号を反転、ピッチはそのまま", { x: rx, y, w: rw, h: 0.4, fontSize: 13 });
  y += 0.5;
  eq(s, "m_aug", rx, y, { k: 0.95 });
  text(s, "収集したサンプルに反転したものを加え、同じ損失で更新（M_o, M_a：観測と行動の反転、Â：アドバンテージ、R：割引報酬和）。実機での実行時は追加の処理なし",
    { x: rx, y: y + 0.42, w: rw, h: 0.75, fontSize: 12.5, color: SUB });
}

// =====================================================================================================
// A16 ドメインランダム化と学習の条件
// =====================================================================================================
{
  const s = slide("A16 ドメインランダム化と学習の条件");
  const c1 = 2.55, c2 = (CW - c1) / 2;
  s.addTable(cells([
    [H("項目"), H("四脚歩行（v31）"), H("起き上がり（getup-v13）・一つの方策")],
    [G("サーボ", 3)],
    [Bd("比例ゲイン K_p"), "25（固定）", "関節ごと・エピソードごとに U(4, 9)"],
    [Bd("微分ゲイン K_d"), "0.5", "0.5"],
    [Bd("トルクの上限"), "仕様の値", "仕様の90%"],
    [Bd("行動の遅れ"), "1周期（20 ms）", "1周期（20 ms）"],
    [G("機体と環境（エピソードごとに一様乱数）", 3)],
    [Bd("摩擦係数"), "倍率 U(0.1, 1.5)", "0.5 × 倍率 U(0.6, 1.4)"],
    [Bd("胴体の質量"), "＋U(−0.1, 0.5) kg", "＋U(−0.08, 0.08) kg"],
    [Bd("胴体の重心"), "U(−0.02, 0.02) m", "U(−0.01, 0.01) m"],
    [Bd("関節オフセット"), "U(−0.02, 0.02) rad", "U(−0.02, 0.02) rad"],
    [Bd("IMUの取り付け誤差"), "なし", "ランダムな軸まわりに0〜3°"],
    [Bd("観測ノイズ（一様乱数の振幅）"), "角速度0.1・重力方向0.05・関節角0.05・関節速度0.1・累積ヨー角誤差0.25（スケール後の値）", "角速度0.1・重力方向0.05・関節角0.01（一つの方策は累積ヨー角誤差0.25も）"],
    [Bd("外乱"), "3秒ごとに胴体の水平速度へ加える（向きは一様、大きさは U(0, v_{max})）。v_{max}は約2,100イテレーションで0→1.0 m/s", "なし（一つの方策は歩行と同じ外乱）"],
    [G("エピソード", 3)],
    [Bd("長さ"), "20秒", "8秒（一つの方策は20秒）"],
    [Bd("初期状態"), "四脚の公称姿勢", "倒れた姿勢のバンク（カリキュラム、A15）。一つの方策は半数が公称姿勢"],
    [Bd("終了条件"), "胴体の高さ＜0.1 m、またはロール・ピッチ＞50°", "時間切れのみ（倒れても続ける）"],
  ]), tableOpts({ x: M, y: 1.15, w: CW, colW: [c1, c2, c2], rowH: 0.29, fontSize: 11.5, margin: [0.02, 0.08, 0.02, 0.08] }));
}

// =====================================================================================================
// A17 一つの方策
// =====================================================================================================
{
  const s = slide("A17 一つの方策：立っている度合いαと報酬の混合の式");
  let y = 1.25;
  const r1 = eq(s, "a_u", M, y, { k: 0.9 });
  eq(s, "a_h", M + r1.w + 0.6, y, { k: 0.9 });
  eq(s, "alpha", M + r1.w + 0.6 + MAN.a_h.w * 0.9 + 0.6, y + (r1.h - eqH("alpha", 0.9)) / 2, { k: 0.9 });
  y += r1.h + 0.08;
  text(s, "u, h_b：胸の向きと胴体の高さ（A14）。0.966・0.175 は成功判定のしきい値（A15）。倒れているとα＝0、四脚で立つとα＝1", { x: M, y, w: CW, h: 0.36, fontSize: 13, color: SUB });
  y += 0.5;
  const r2 = eq(s, "mix", M, y, { k: 0.9 });
  text(s, [
    { text: "C：共通の項目（αによらない）", options: { breakLine: true } },
    { text: "G：起き上がりの項目、W：歩行の項目", options: { breakLine: true } },
    { text: "各項目の式は A10・A11・A14 と同じ" },
  ], { x: M + r2.w + 0.4, y: y - 0.02, w: CW - r2.w - 0.4, h: r2.h + 0.1, fontSize: 13, color: SUB, valign: "middle" });
  y += r2.h + 0.2;
  hline(s, M, y, CW, GRAY);
  y += 0.12;
  text(s, "指令への追従の4項目（共通）は、胴体の速度に α を掛けて計算する（倒れている間は止まっているとみなす）", { x: M, y, w: CW, h: 0.4, fontSize: 15, bold: true, color: NAVY });
  y += 0.5;
  eqRows(s, [
    { n: "並進速度の追従", f: "u_lin", note: "倒れたまま転がっても、指令への追従にはならない" },
    { n: "旋回の追従", f: "u_ang", note: "" },
    { n: "速度追従誤差", f: "u_drift", note: "倒れている間も、指令の分だけペナルティを受ける（倒れたままでいる方が得にならない）" },
    { n: "累積ヨー角誤差", f: "u_head", note: "立っている間だけためる（α＝1なら四脚歩行と同じ）。実機で動かした方策の式" },
  ], { x: M, y, colN: 2.2, maxW: 4.6, noteX: M + 7.0, noteW: CW - 7.0, k: 0.95, minH: 0.62 });
}

// =====================================================================================================
// A18 PPO
// =====================================================================================================
{
  const s = slide("A18 PPOの更新式と学習の設定");
  const y = eqRows(s, [
    { n: "確率の比", f: "p_ratio", note: "π_θ：方策（観測 o_t から行動 a_t の確率）。θ_{old}：データを集めたときのパラメータ" },
    { n: "方策の目的関数", f: "p_clip", note: "比を 1±ε に制限し、1回の更新で方策が変わりすぎないようにする" },
    { n: "アドバンテージ（GAE）", f: "p_gae", note: "V：価値関数（その状態からの割引報酬和の予測）" },
    { n: "損失", f: ["p_loss", "p_bound"], note: "L^V：価値関数の誤差（クリップあり）、H：エントロピー。L^{bound}：行動の平均 μ が±1を超えた分（起き上がり・一つの方策のみ）" },
    { n: "学習率 η", f: "p_lr", note: "更新前後の方策のKLダイバージェンスで調整（初期値10^{−3}、範囲10^{−5}〜10^{−2}）" },
  ], { x: M, y: 1.18, colN: 2.4, maxW: 5.9, noteX: M + 8.45, noteW: CW - 8.45, k: 0.9, minH: 0.52 });
  const c1 = 3.6, c2 = (CW - c1) / 2;
  s.addTable(cells([
    [H("項目"), H("四脚歩行"), H("起き上がり・一つの方策")],
    [Bd("ネットワーク（方策・価値関数）"), "3層 128・64・32（ELU）", "3層 256・128・64（ELU）、観測の正規化あり"],
    [Bd("価値関数の入力"), "観測＋特権観測（非対称）", "観測＋特権観測（非対称）"],
    [Bd("行動の標準偏差"), "学習する（初期値0.5）", "0.5に固定"],
    [Bd("係数 c_v・c_e・c_b"), "1.0・0.01・なし", "1.0・0・0.01"],
    [Bd("1イテレーション"), { text: "4096体 × 24周期 ＝ 98,304サンプル、5エポック × 4ミニバッチ、ε＝0.2", options: { colspan: 2 } }],
  ]), tableOpts({ x: M, y: y + 0.15, w: CW, colW: [c1, c2, c2], rowH: 0.3, fontSize: 12 }));
}

// ---- 書き出し: ZIP の中のフォルダーの項目を除く（本編と同じ。validate.py の注意） ----
pres.writeFile({ fileName: OUT })
  .then(() => JSZip.loadAsync(fs.readFileSync(OUT)))
  .then(async (zip) => {
    const out = new JSZip();
    for (const k of Object.keys(zip.files)) {
      if (zip.files[k].dir) continue;
      out.file(k, await zip.files[k].async("nodebuffer"), { createFolders: false });
    }
    return out.generateAsync({ type: "nodebuffer", compression: "DEFLATE" });
  })
  .then((buf) => { fs.writeFileSync(OUT, buf); console.log("→", OUT); });
