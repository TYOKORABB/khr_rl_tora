// 12/4 のゼミの付録（数式）だけのスライド（2026-12-04）。本編（make_seminar_20261204_deck.js）とは別のファイルに書き出す。
//
// 本人「付録に、各種数式を追加したい。独立させて、付録だけのスライドを作成して。後からこっちで合成するわ。」
// → 本編の付録 A1〜A8 に続けて A9〜A23（12/4 本人「なるべく全部の項に説明を入れたい」で、すべての項目に意味・ねらいを足して 15 枚に）。大きさ（16:9、13.333 × 7.5 in）・白い背景・文字（Yu Gothic）・色・題の位置は本編と同じ。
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
// 報酬の表: 列は [区分, 項目, 式, 意味, 重み]。行は { g: 区分（最初の行だけ書く）, n: 項目, f: 式のキー, d: 意味, w: 重み }
const DFS = 12;   // 意味の列の文字の大きさ
function rewardTable(s, rows, o) {
  const x0 = o.x || M, colG = o.colG || 1.35, colN = o.colN || 1.7, colF = o.colF || 4.2, colW = 0.8, k = o.k || 0.88;
  const colD = CW - colG - colN - colF - colW;
  const x1 = x0 + colG, x2 = x1 + colN, x3 = x2 + colF, x4 = x3 + colD;
  let y = o.y;
  s.addShape(pres.shapes.RECTANGLE, { x: x0, y, w: CW, h: 0.34, fill: { color: NAVY }, line: { color: NAVY } });
  const hd = { y, h: 0.34, fontSize: 13, bold: true, color: "FFFFFF", valign: "middle" };
  text(s, "区分", Object.assign({ x: x0 + 0.08, w: colG - 0.1 }, hd));
  text(s, "項目", Object.assign({ x: x1 + 0.08, w: colN - 0.1 }, hd));
  text(s, "式（報酬項目 r_k）", Object.assign({ x: x2 + 0.08, w: colF - 0.1 }, hd));
  text(s, "意味", Object.assign({ x: x3 + 0.08, w: colD - 0.1 }, hd));
  text(s, "重み w_k", Object.assign({ x: x4, w: colW - 0.06, align: "right" }, hd));
  y += 0.34;
  for (const r of rows) {
    const hD = nLines(r.d, colD - 0.16, DFS) * DFS / 72 * 1.38 + 0.16;
    const h = Math.max(o.minH || 0.5, eqH(r.f, k) + 0.14, hD);
    if (r.g !== undefined) {
      hline(s, x0, y, CW, GRAY);
      text(s, r.g, { x: x0 + 0.08, y: y + 0.07, w: colG - 0.12, h: 0.6, fontSize: 12, bold: true, color: NAVY });
    } else hline(s, x1, y, CW - colG);
    text(s, r.n, { x: x1 + 0.08, y, w: colN - 0.12, h, fontSize: 13, valign: "middle" });
    eq(s, r.f, x2 + 0.08, y + h / 2, { k, mid: true, maxW: colF - 0.16 });
    text(s, r.d, { x: x3 + 0.08, y, w: colD - 0.14, h, fontSize: DFS, color: SUB, valign: "middle" });
    text(s, r.w, { x: x4, y, w: colW - 0.06, h, fontSize: 14, bold: true, align: "right", valign: "middle", color: r.w.startsWith("−") ? RED : INK });
    y += h;
  }
  hline(s, x0, y, CW, GRAY);
  return y;
}
// 表の下の「記号」: 文字列を左右 2 列に分けて流す。imgs は [式のキー, 説明] を 2 列の格子に置く（式の右に説明）
function symbols(s, y, strs, o = {}) {
  const fs0 = o.fontSize || 12, lh = fs0 / 72 * 1.45;
  text(s, "記号", { x: M, y, w: 1.0, h: 0.3, fontSize: 13, bold: true, color: NAVY });
  y += 0.34;
  if (o.imgs) {
    const cw = CW / 2;
    let yRow = y, hRow = 0;
    o.imgs.forEach(([key, cap], i) => {
      const cx = M + (i % 2) * cw;
      if (i % 2 === 0 && i > 0) { yRow += hRow + 0.08; hRow = 0; }
      const r = eq(s, key, cx, yRow, { k: o.k || 0.8 });
      const capW = cw - r.w - 0.3;
      const hc = nLines(cap, capW, fs0) * lh;
      text(s, cap, { x: cx + r.w + 0.15, y: yRow + Math.max(0, (r.h - hc) / 2), w: capW, h: Math.max(hc, r.h), fontSize: fs0, color: SUB });
      hRow = Math.max(hRow, r.h, hc);
    });
    y = yRow + hRow + 0.1;
  }
  if (strs && strs.length) {
    const half = Math.ceil(strs.length / 2), cw = CW / 2 - 0.15;
    [strs.slice(0, half), strs.slice(half)].forEach((col, c) => {
      if (!col.length) return;
      const h = col.reduce((a, t) => a + nLines(t, cw, fs0) * lh + 0.05, 0);
      text(s, col.map((t, i) => ({ text: t, options: { breakLine: i < col.length - 1 } })),
        { x: M + c * (CW / 2), y, w: cw, h, fontSize: fs0, color: SUB, paraSpaceAfter: 3 });
    });
  }
}
// 式の行: 左に名前、右に式（とその下の補足の式）
function eqRows(s, rows, o) {
  let y = o.y;
  for (const r of rows) {
    const keys = Array.isArray(r.f) ? r.f : [r.f];
    const hs = keys.map((kk) => eqH(kk, o.k || 1));
    const nfs = o.noteFs || 13;
    const hN = r.note ? nLines(r.note, o.noteW - 0.05, nfs) * nfs / 72 * 1.4 + 0.12 : 0;
    const h = Math.max(o.minH || 0.5, hs.reduce((a, b) => a + b, 0) + 0.08 * (keys.length - 1) + 0.16, hN);
    text(s, r.n, { x: o.x, y, w: o.colN - 0.1, h, fontSize: o.fontSize || 14, bold: true, color: NAVY, valign: "middle" });
    let yy = y + (h - (hs.reduce((a, b) => a + b, 0) + 0.08 * (keys.length - 1))) / 2;
    keys.forEach((kk, i) => { eq(s, kk, o.x + o.colN, yy, { k: o.k || 1, maxW: o.maxW }); yy += hs[i] + 0.08; });
    if (r.note) text(s, r.note, { x: o.noteX, y, w: o.noteW, h, fontSize: nfs, color: SUB, valign: "middle" });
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
    { n: "トルク（PD制御）", f: "w_pd", note: "目標関節角との差に比例したトルクと、関節速度に比例した減衰。制御周期Δt＝0.02 s（50 Hz）。トルクは関節ごとの仕様の上限まで" },
    { n: "進行方向の座標系", f: "w_loco", note: "上付きb：胴体座標系（実機のIMUと同じ、観測に使う）。R_0：公称姿勢の回転（y軸まわり90°）。速度と傾きの報酬はこの座標系で計算" },
    { n: "累積ヨー角誤差", f: "w_head", note: "c_ω：旋回の指令、ω_z：ヨー角速度。古い誤差は少しずつ忘れる（時定数 Δt ÷ 0.002＝10秒）。観測にも入れる" },
    { n: "歩容の位相", f: ["w_phase", "w_phase2"], note: "φ：0.5秒で0→1を繰り返す時刻。o_i：左前・右前・左後・右後のずれ（対角の脚が同時に動くトロット）。φ_i＜0.55で立脚、φ_i≧0.55で遊脚（s_i＝1）" },
    { n: "指令", f: "w_cmd", note: "前後・左右の速度 [m/s] と旋回の角速度 [rad/s]。4秒ごとに一様乱数で引き直す（エピソードは20秒）" },
  ], { x: M, y: 1.25, colN: 2.25, maxW: 5.6, noteX: M + 8.0, noteW: CW - 8.0, k: 0.92, minH: 0.86 });
}

// =====================================================================================================
// A10〜A13 四脚歩行の報酬（18 項目）
// =====================================================================================================
{
  const s = slide("A10 四脚歩行の報酬の式（1）指令への追従・生存");
  eq(s, "r_total", M, 1.16, { k: 0.88 });
  text(s, "毎周期、報酬項目 r_k に重み w_k を掛けて足す（重みが正なら報酬、負ならペナルティ）。18項目をA10〜A13に分けて示す", { x: M + 4.1, y: 1.16, w: CW - 4.1, h: 0.5, fontSize: 13, color: SUB, valign: "middle" });
  const y = rewardTable(s, [
    { g: "指令への追従", n: "並進速度の追従", f: "r_lin", w: "+5.0", d: "前後・左右の速度が指令に近いほど大きい。一致で1、誤差0.28 m/sで約0.37" },
    { n: "旋回の追従", f: "r_ang", w: "+1.0", d: "ヨー角速度が旋回の指令に近いほど大きい。一致で1" },
    { n: "速度追従誤差", f: "r_drift", w: "−10", d: "指令との差の二乗和。上の2項目はexpの形のため小さな誤差をほとんど罰さない。直進中の横流れや向きの変化、その場旋回中の前後の流れまで罰する" },
    { n: "累積ヨー角誤差", f: "r_head", w: "−10", d: "向きのずれの二乗。ヨー角速度の小さな誤差でも時間とともに進む向きがずれるので、その積分を罰する" },
    { g: "生存", n: "生存", f: "r_alive", w: "+0.5", d: "転倒せずに続いている間、毎周期1。早く転倒して終わる方が得にならないようにする" },
  ], { y: 1.78 });
  symbols(s, y + 0.2, [
    "v, ω：進行方向の座標系での胴体の速度・角速度（A9）",
    "c＝(c_x, c_y, c_ω)：指令（前後・左右の速度、旋回の角速度）",
    "e_t：累積ヨー角誤差（A9の漏れのある積分）",
    "転倒：胴体の高さ＜0.1 m、またはロール・ピッチ＞50°でエピソードを終える",
  ]);
}
{
  const s = slide("A11 四脚歩行の報酬の式（2）歩容の形成");
  const y = rewardTable(s, [
    { g: "歩容の形成", n: "足上げ", f: "r_clear", w: "+1.0", d: "遊脚の足を、接地しているときの高さから目標の量だけ上げると最大。足を引きずる歩き方を防ぐ。前脚と後脚で接地時の高さが違うため、絶対の高さでなく接地時からの量で測る" },
    { n: "遊脚の膝の曲げ", f: "r_knee", w: "+1.8", d: "遊脚の後脚の膝を、立脚中の膝角より曲げた分（0.25 radで頭打ち）。膝を一定の角度で固定すると0になるので、曲げ伸ばししないと得られない" },
    { n: "位相どおりの接地", f: "r_gait", w: "+0.18", d: "トロットの位相どおりの脚の数（0〜4）。立脚の足が接地し、遊脚の足が離れていれば1" },
  ], { y: 1.25, minH: 0.95 });
  symbols(s, y + 0.25, [
    "s_i：遊脚なら1、立脚なら0（歩容の位相 φ_i で決まる、A9）。i：4本の脚",
    "z_i：足の高さ。z_i^0：最初の周期（四脚の公称姿勢で接地）の足の高さ",
    "h_i^{tgt}：足上げの目標。前脚0.012 m、後脚0.020 m",
    "k：後脚の膝（2関節）。q_k：膝の関節角",
    "c_i：足が接地していれば1（鉛直方向の接触力＞1 N）",
  ], { imgs: [["r_knee_ema", "q̄_k：立脚中だけ更新する膝角の平均（遊脚中は更新しない）"]] });
}
{
  const s = slide("A12 四脚歩行の報酬の式（3）姿勢の維持");
  const y = rewardTable(s, [
    { g: "姿勢の維持", n: "胴体の傾き", f: "r_ori", w: "−5.0", d: "公称姿勢（胴体を前傾した四脚の姿勢）からの傾き。傾きがなければ0" },
    { n: "足裏の水平", f: "r_feet", w: "−4.5", d: "後脚の足裏の傾き。接地中と着地直前だけ罰する（遊脚の途中は膝を曲げられるように対象外）。足の縁やつま先だけで着くのを防ぐ" },
    { n: "胴体の高さ", f: "r_h", w: "−3.0", d: "胴体の高さと公称姿勢の高さの差の二乗。しゃがむ・伸び上がるのを防ぐ" },
    { n: "ロール・ピッチ角速度", f: "r_wxy", w: "−0.2", d: "胴体の左右・前後の揺れの速さ" },
    { n: "上下方向の速度", f: "r_vz", w: "−0.1", d: "胴体の上下の動き。跳ねる歩き方を防ぐ" },
  ], { y: 1.25, minH: 0.6 });
  symbols(s, y + 0.25, [
    "g：重力方向の単位ベクトル（進行方向の座標系）。公称姿勢の傾きのとき (0, 0, −1)",
    "n_k：後脚の足裏の法線（ワールド座標）。足裏が水平なら (0, 0, 1)",
    "m_k：接地中、または着地直前（φ≧0.8）なら1",
    "z：胴体の高さ、z^{tgt}＝0.1946 m（公称姿勢の高さ）",
    "ω, v：進行方向の座標系での胴体の角速度・速度",
  ]);
}
{
  const s = slide("A13 四脚歩行の報酬の式（4）トルク・動きの滑らかさ");
  const y = rewardTable(s, [
    { g: "トルク", n: "トルク上限", f: "r_tlim", w: "−12", d: "トルクが仕様の60%を超えた分の二乗。トルクが上限に張りつく動きを防ぎ、実機のサーボの負担を減らす" },
    { n: "トルクの二乗和", f: "r_tau", w: "−0.0005", d: "全関節のトルクの大きさ。小さいトルクで歩くように促す" },
    { g: "動きの滑らかさ", n: "行動の変化", f: "r_rate", w: "−0.02", d: "前の周期からの行動の変化。目標関節角の急な変化を防ぐ" },
    { n: "行動の2階差分", f: "r_jerk", w: "−0.01", d: "行動の変化の変化（躍度にあたる）。周期ごとに向きが反転するカクカクした動きを防ぐ" },
    { n: "関節速度", f: "r_dq", w: "−0.001", d: "関節の速さ。速すぎる関節の動きを防ぐ" },
  ], { y: 1.25, minH: 0.6 });
  symbols(s, y + 0.25, [
    "τ_j：関節トルク。τ_j^{max}：関節ごとのトルクの仕様",
    "a_t：行動（22次元）。a_{t−1}, a_{t−2}：1・2周期前の行動",
    "q̇：関節速度（22次元）",
  ]);
}

// =====================================================================================================
// A14 評価指標と 2σ
// =====================================================================================================
{
  const s = slide("A14 評価指標と2σの判定の式");
  text(s, [
    { text: "測定の条件：", options: { bold: true, color: NAVY } },
    { text: "指令は前進0.3 m/s で固定、128体、12秒のうち最初の2秒を除く10秒（T＝10 s）。ドメインランダム化と観測ノイズはなし、測定3回の平均。個体差（関節オフセット）のあり・なしの2条件" },
  ], { x: M, y: 1.2, w: CW, h: 0.62, fontSize: 14 });
  const y = eqRows(s, [
    { n: "進行方向", f: "e_head", note: "p_k：測定開始からk周期目の胴体の水平位置。開始1秒後の向きを進行方向hとし、h_⊥はhに直交する向き" },
    { n: "前進速度", f: "e_speed", note: "p_N：最後の位置。進行方向に進んだ距離 ÷ 時間 [m/s]。指令0.3 m/sにどこまで近いか" },
    { n: "横方向ドリフト率", f: "e_drift", note: "進んだ距離に対する、直交方向のずれの割合 [%]。まっすぐ進めているか" },
    { n: "トルクの99%点", f: "e_p99", note: "全関節・全時刻・全個体の|τ|/τ^{max}を並べた99パーセンタイル [%]。上限近くのトルクをどれだけ使うか" },
    { n: "シード間のばらつき", f: "e_sigma", note: "x_s：同じ設定（v23）をシード1〜4で学習した方策の指標の値（母標準偏差）" },
    { n: "判定", f: "e_judge", note: "x̄_A, x̄_B：比べる2つの版の値（各3シードの平均）。超えたときだけ改善・悪化とし、超えないときは区別できないとする" },
  ], { x: M, y: 1.9, colN: 2.4, maxW: 4.4, noteX: M + 6.9, noteW: CW - 6.9, k: 0.9, minH: 0.66 });
  text(s, [
    { text: "2σの値（個体差ありの条件）：", options: { bold: true, color: NAVY } },
    { text: "前進速度0.0093 m/s（約0.01）、横方向ドリフト率4.4 pt、トルクの99%点1.7 pt" },
  ], { x: M, y: y + 0.12, w: CW, h: 0.4, fontSize: 14 });
}

// =====================================================================================================
// A15 起き上がりの目標関節角とトルク
// =====================================================================================================
{
  const s = slide("A15 起き上がりの目標関節角とトルクの式");
  const y = eqRows(s, [
    { n: "① 行動の制限", f: "g_clip", note: "方策の出力を−1〜1に切る" },
    { n: "② 公称姿勢まわりの写像", f: ["g_map", "g_s"], note: "行動0で公称姿勢、+1・−1で可動域の端の手前（最大1.2 rad）。公称姿勢から両端までの距離が違うため、正と負で幅 s^+, s^- を分ける" },
    { n: "③ 変化の速さの制限", f: "g_rate", note: "目標関節角は1周期に最大Δ＝0.03 rad（1.5 rad/s）しか動かさない。急な動きを防ぐ" },
    { n: "④ 可動域の制限", f: "g_lim", note: "目標関節角を可動域の端から m＝0.03 rad 内側に収める" },
    { n: "⑤ 目標関節角の範囲", f: "g_gap", note: "観測した関節角 ± d（0.08 rad）に収める。床に押さえられて動けない関節で、目標関節角だけが離れてトルクが上限に張りつくのを防ぐ。このあと④をもう一度行う" },
    { n: "⑥ トルク（PD制御）", f: "g_pd", note: "1周期前の目標関節角に追従する（1周期の遅れ）。K_{p,j}は関節ごと・エピソードごとにU(4, 9)、K_d＝0.5、上限は仕様の90%" },
  ], { x: M, y: 1.15, colN: 2.35, maxW: 4.8, noteX: M + 7.3, noteW: CW - 7.3, k: 0.82, minH: 0.52, noteFs: 12 });
  text(s, "記号：q*：四脚の公称姿勢、q^{lo}, q^{hi}：可動域の下限・上限、q^{obs}：直前に観測した関節角、δ_j：関節オフセット U(−0.02, 0.02) rad、τ_j^{max}：トルクの仕様。①〜⑤は毎周期（20 ms）行う",
    { x: M, y: y + 0.06, w: CW, h: 0.5, fontSize: 12, color: SUB });
  const by = y + 0.62;
  s.addShape(pres.shapes.RECTANGLE, { x: M, y: by, w: CW, h: 0.95, fill: { color: "FFFFFF" }, line: { color: NAVY, width: 1 } });
  text(s, "床に押さえられて動けない関節（q ≈ q^{obs}）で出せるトルク", { x: M + 0.15, y: by + 0.06, w: CW - 0.3, h: 0.34, fontSize: 14, bold: true, color: NAVY });
  eq(s, "g_max", M + 0.2, by + 0.64, { k: 0.95, mid: true });
  text(s, "例：K_p＝7 のとき、d＝0.05 rad で0.35 N·m、d＝0.08 rad で0.56 N·m（1.6倍）。剛性が低い条件ほど、範囲 d が出せるトルクを決める",
    { x: M + 2.2, y: by + 0.4, w: CW - 2.35, h: 0.48, fontSize: 13, valign: "middle" });
}

// =====================================================================================================
// A16・A17 起き上がりの報酬（10 項目）
// =====================================================================================================
{
  const s = slide("A16 起き上がりの報酬の式（1）胸の向き・高さ・姿勢・成功");
  text(s, "u（胸の向き）が大きくなるにつれて、得られる項目が①→②→③の順に増える（寝返り → 胴体の持ち上げ → 姿勢を整えて静止）", { x: M, y: 1.15, w: CW, h: 0.4, fontSize: 13, color: SUB, valign: "middle" });
  const y = rewardTable(s, [
    { g: "① 胸を下に向ける", n: "胸の向き", f: "gr_up", w: "+1.0", d: "胸が床を向くほど大きい。仰向け0、横向き0.25、四脚の姿勢1。どの姿勢でも得られる" },
    { g: "② 胴体を持ち上げる", n: "高さ", f: "gr_h", w: "+2.0", d: "胴体と胸の高さ（うつ伏せ0〜四脚の姿勢1）の平均。u＝0.7で半分効く（胸がほぼ下を向いてから）。仰向けのまま腰を上げても得られない" },
    { g: "③ 四脚の姿勢で静止する", n: "姿勢", f: "gr_pose", w: "+2.0", d: "関節角が公称姿勢に近いほど大きい（ē＝0.25²で約0.37）。u＝0.9で半分効き、胴体の高さ0.15→0.18 mで0→1" },
    { n: "成功", f: "gr_succ", w: "+3.0", d: "成功条件（A18）を満たしている間。胴体の速度・角速度が小さいほど大きい（止まって立つ）" },
  ], { y: 1.62, colG: 1.75, colN: 1.25, colF: 4.55, k: 0.8, minH: 0.66 });
  symbols(s, y + 0.18, [], { k: 0.78, imgs: [
    ["u_def", "u：重力方向を胴体座標系で表したときの、胸の法線方向の成分（四脚の姿勢1、横向き0、仰向け−1）"],
    ["h_hat", "ĥ_b, ĥ_c：胴体・胸の高さ（うつ伏せ0、四脚の姿勢1）。h_b：胴体の高さ [m]"],
    ["sig", "sig：0から1へ滑らかに変わる関数（x＝0で0.5）"],
    ["e_bar", "ē：公称姿勢との差の二乗の、22関節の平均"],
  ] });
}
{
  const s = slide("A17 起き上がりの報酬の式（2）不適切な動作の抑制と機体の保護");
  const y = rewardTable(s, [
    { g: "不適切な動作の抑制と機体の保護", n: "接地部位", f: "gr_contact", w: "−1.0", d: "胴体が0.12 mより上がったあと、手足の先端以外（肘・膝・胴体など）で床に接している部位の数。肘や膝をついたまま止まるのを防ぐ" },
    { n: "トルク上限", f: "gr_tlim", w: "−10", d: "トルクが仕様のθ倍を超えた分の二乗。θ＝0.6は立っている間の押し付けを止めるため。寝返りの力まで抑えないように、胸が下を向くまで（u＜0.7）は0.85" },
    { n: "可動域の端", f: "gr_lim", w: "−5.0", d: "可動域の端から0.03 rad以内にある関節の数。関節を端に押し当てる動きを防ぐ" },
    { n: "関節速度の上限", f: "gr_dq", w: "−0.5", d: "6 rad/sを超えた分の関節の速さ。速すぎる動きを防ぐ" },
    { n: "起立後の揺れ", f: "gr_smooth", w: "−2.0", d: "四脚で立っている間（S^0_t＝1）の目標関節角の変化。全関節が上限Δいっぱいで動くと1。実機で立ったあと胴体が揺れたため追加" },
    { n: "行動の変化", f: "r_rate", w: "−0.005", d: "前の周期からの行動の変化。重みを小さくして、急な変化だけを抑える" },
  ], { y: 1.22, colG: 1.75, colN: 1.6, colF: 4.0, k: 0.8, minH: 0.62 });
  symbols(s, y + 0.18, [
    "N_c：手足の先端以外で床に接している部位の数",
    "τ_j^{max}：関節ごとのトルクの仕様。θ：0.85（u＜0.7）、0.6（u≧0.7）",
    "S^0_t：立っている（成功条件のうち角速度を除いたもの、A18）",
    "Δ＝0.03 rad：目標関節角の1周期あたりの変化の上限（A15）",
  ]);
}

// =====================================================================================================
// A18 成功判定
// =====================================================================================================
{
  const s = slide("A18 起き上がりの成功判定");
  eq(s, "s_stand", M + 0.1, 1.2, { k: 1.0 });
  eq(s, "s_succ", M + 0.1, 1.72, { k: 1.0 });
  text(s, "S^0_t：立っている（角速度を除く4条件）。S_t：止まって立っている（5条件）", { x: M + 3.4, y: 1.69, w: CW - 3.4, h: 0.4, fontSize: 13, color: SUB, valign: "middle" });
  s.addTable(cells([
    [H("条件"), H("しきい値"), H("意味")],
    [Bd("胸の向き"), "u ＞ 0.966", "胸の法線と鉛直下向きのなす角θが15°未満（胸がほぼ真下を向く）"],
    [Bd("関節角"), "max_j |q_j − q_j*| ＜ 0.3 rad", "22関節すべてが公称姿勢から0.3 rad以内（四脚の姿勢になっている）"],
    [Bd("胴体の高さ"), "h_b ≧ 0.175 m", "胴体が四脚の姿勢の高さ近くまで上がっている"],
    [Bd("接地部位"), "N_c ＝ 0", "手足の先端だけで床に接している（肘・膝・胴体は床に着いていない）"],
    [Bd("角速度"), "‖ω‖ ＜ 0.5 rad/s", "胴体がほぼ止まっている（S_t だけの条件）"],
  ]), tableOpts({ x: M, y: 2.35, w: CW, colW: [1.7, 3.2, CW - 4.9], rowH: 0.42, fontSize: 13 }));
  eq(s, "s_angle", M + 0.1, 5.05, { k: 1.0 });
  text(s, "u は重力方向の胸の法線方向の成分なので、u＝cos θ（cos 15°≈0.966）", { x: M + 3.4, y: 5.0, w: CW - 3.4, h: 0.42, fontSize: 13, color: SUB, valign: "middle" });
  text(s, [
    { text: "成功：", options: { bold: true, color: NAVY } }, { text: "S_t＝1 が50周期（1.0秒）続くこと。エピソード（8秒）の中で1回でも満たせば成功とする", options: { breakLine: true } },
    { text: "S^0_t の使い道：", options: { bold: true, color: NAVY } }, { text: "カリキュラムの昇格の判定（A19）と、起立後の揺れの報酬（A17）" },
  ], { x: M, y: 5.6, w: CW, h: 0.8, fontSize: 14, paraSpaceAfter: 4 });
}

// =====================================================================================================
// A19 カリキュラムと左右反転
// =====================================================================================================
{
  const s = slide("A19 起き上がりのカリキュラムと左右反転");
  const lw = 6.2;
  text(s, "カリキュラム", { x: M, y: 1.15, w: lw, h: 0.36, fontSize: 18, bold: true, color: NAVY });
  s.addTable(cells([[H("段階"), H("初期状態（u_0：最初の u）"), H("身につけること")],
    [Bd("L0"), "四脚の公称姿勢の近く", "四脚の姿勢を保つ・整える"],
    [Bd("L1"), "倒れた姿勢のうち u_0≧0.9（ほぼうつ伏せ）", "胴体を持ち上げる"],
    [Bd("L2"), "u_0≧0.5", "傾いた姿勢から胸を下に向ける"],
    [Bd("L3"), "倒れた姿勢すべて＋歩行中の転倒（半数は苦手な、脱力して倒れた u_0＜0.5 の姿勢）", "仰向け・横向きからの寝返りを含む全体"]]),
    tableOpts({ x: M, y: 1.58, w: lw, colW: [0.55, 3.25, lw - 3.8], rowH: 0.36, fontSize: 12 }));
  text(s, [
    { text: "昇格：", options: { bold: true } }, { text: "現在の段階の直近2000エピソードで、最後の1秒が S^0_t＝1 の割合が75%以上になったら次の段階へ（前回の昇格から200イテレーション以上）。易しい段階で立てるようになってから進む", options: { breakLine: true } },
    { text: "配分：", options: { bold: true } }, { text: "現在の段階70%、L0 15%、合格した段階15%。前の段階でできたことを忘れないように混ぜる" },
  ], { x: M, y: 4.55, w: lw, h: 1.9, fontSize: 13, paraSpaceAfter: 6 });

  const rx = M + lw + 0.4, rw = CW - lw - 0.4;
  text(s, "左右反転（データ拡張）", { x: rx, y: 1.15, w: rw, h: 0.36, fontSize: 18, bold: true, color: NAVY });
  text(s, "ねらい：機体は左右対称なので、反転した動作も正しい動作。左側が下の横倒しから起き上がれないなどの左右差をなくす", { x: rx, y: 1.58, w: rw, h: 0.62, fontSize: 13 });
  let y = 2.3;
  eq(s, "m_vec", rx, y, { k: 0.95 });
  text(s, "重力方向・速度（胴体座標系。x：胸の法線、y：左、z：頭側）。左右（y）だけ符号が変わる", { x: rx + 2.55, y: y - 0.08, w: rw - 2.55, h: 0.62, fontSize: 12.5, color: SUB, valign: "middle" });
  y += 0.7;
  eq(s, "m_ang", rx, y, { k: 0.95 });
  text(s, "角速度。回転の向きを表すので、x・zの符号が変わる", { x: rx + 3.5, y: y - 0.08, w: rw - 3.5, h: 0.62, fontSize: 12.5, color: SUB, valign: "middle" });
  y += 0.7;
  text(s, [{ text: "関節と行動：", options: { bold: true } }, { text: "左右を入れ替え（左肩 ↔ 右肩）、ロール・ヨーは符号を反転、ピッチはそのまま" }], { x: rx, y, w: rw, h: 0.5, fontSize: 13 });
  y += 0.62;
  eq(s, "m_aug", rx, y, { k: 0.95 });
  text(s, "集めたサンプル（観測o、行動a）に反転したものを加え、同じ損失で更新する。M_o, M_a：観測と行動の反転、Â：アドバンテージ、R：割引報酬和（反転しても同じ値を使う）",
    { x: rx, y: y + 0.45, w: rw, h: 0.8, fontSize: 12.5, color: SUB });
  text(s, "実機での実行時は追加の処理なし（学習のときだけ使う）", { x: rx, y: y + 1.3, w: rw, h: 0.4, fontSize: 13 });
}

// =====================================================================================================
// A20 ドメインランダム化、A21 学習の条件
// =====================================================================================================
{
  const s = slide("A20 ドメインランダム化（エピソードごとに一様乱数）");
  const c1 = 2.2, c2 = 2.95, c3 = 3.2;
  s.addTable(cells([
    [H("項目"), H("四脚歩行（v31）"), H("起き上がり・一つの方策"), H("模しているもの・ねらい")],
    [Bd("摩擦係数"), "倍率 U(0.1, 1.5)", "0.5 × 倍率 U(0.6, 1.4)", "床の材質の違い（滑りやすい床から滑りにくい床まで）"],
    [Bd("胴体の質量"), "＋U(−0.1, 0.5) kg", "＋U(−0.08, 0.08) kg", "質量の誤差、電池や配線の違い"],
    [Bd("胴体の重心"), "U(−0.02, 0.02) m", "U(−0.01, 0.01) m", "部品の配置による重心のずれ"],
    [Bd("関節オフセット"), "U(−0.02, 0.02) rad", "U(−0.02, 0.02) rad", "サーボの取り付け角度の誤差（個体差）"],
    [Bd("IMUの取り付け誤差"), "なし", "ランダムな軸まわりに0〜3°", "IMUの傾き。重力方向の観測がずれる"],
    [Bd("比例ゲイン K_p"), "25（固定）", "関節ごとに U(4, 9)", "起き上がり：実機の剛性のばらつきと、剛性が低い条件に備える。歩行は学習・実機とも25"],
    [Bd("観測ノイズ（一様乱数の振幅）"), "角速度0.1・重力方向0.05・関節角0.05・関節速度0.1・累積ヨー角誤差0.25（スケール後の値、毎周期）", "角速度0.1・重力方向0.05・関節角0.01（一つの方策は累積ヨー角誤差0.25も）", "センサの雑音。累積ヨー角誤差の雑音はジャイロの積分誤差を想定"],
    [Bd("外乱"), "3秒ごとに胴体の水平速度へ加える（向きは一様、大きさ U(0, v_{max})）。v_{max}は約2,100イテレーションで0→1.0 m/s", "なし（一つの方策は歩行と同じ）", "押されても転倒しないように。最初は弱く、歩けるようになってから強くする"],
  ]), tableOpts({ x: M, y: 1.2, w: CW, colW: [c1, c2 + 0.6, c3, CW - c1 - c2 - 0.6 - c3], rowH: 0.42, fontSize: 12 }));
}
{
  const s = slide("A21 学習の条件（サーボ・エピソード・指令）");
  const c1 = 2.2, c2 = 2.95, c3 = 3.2;
  s.addTable(cells([
    [H("項目"), H("四脚歩行（v31）"), H("起き上がり・一つの方策"), H("説明")],
    [G("サーボ", 4)],
    [Bd("微分ゲイン K_d"), "0.5", "0.5", "関節速度に比例してトルクを減らす（減衰）"],
    [Bd("トルクの上限"), "仕様の値", "仕様の90%", "起き上がりは仕様の90%までの力で立つ動きを学ばせる（実機のサーボに余裕を残す）"],
    [Bd("行動の遅れ"), "1周期（20 ms）", "1周期（20 ms）", "実機の通信・計算による遅れを模す"],
    [G("エピソード", 4)],
    [Bd("長さ"), "20秒", "8秒（一つの方策は20秒）", "歩行は指令を4秒ごとに5回引き直す長さ。起き上がりは8秒以内に立つことを求める"],
    [Bd("初期状態"), "四脚の公称姿勢", "倒れた姿勢のバンク（A19）。一つの方策は半数が公称姿勢", "起き上がりはさまざまな倒れ方から始める"],
    [Bd("終了条件"), "胴体の高さ＜0.1 m、またはロール・ピッチ＞50°", "時間切れのみ（倒れても続ける）", "歩行は転倒を失敗として終える。起き上がりは倒れた状態からの立ち直りを学ぶため続ける"],
    [G("指令", 4)],
    [Bd("指令"), "前後・左右・旋回を4秒ごとに一様乱数（A9）", "なし（一つの方策は歩行と同じ）", "前後・左右・旋回の歩行をまとめて学ぶ"],
    [Bd("並列に動かす体"), "4096体", "4096体", "1イテレーションで4096体 × 24周期のサンプルを集める（A23）"],
  ]), tableOpts({ x: M, y: 1.15, w: CW, colW: [c1, c2 + 0.6, c3, CW - c1 - c2 - 0.6 - c3], rowH: 0.34, fontSize: 11.5, margin: [0.02, 0.08, 0.02, 0.08] }));
}

// =====================================================================================================
// A22 一つの方策
// =====================================================================================================
{
  const s = slide("A22 一つの方策：立っている度合いαと報酬の混合の式");
  let y = eqRows(s, [
    { n: "胸の向きの度合い", f: "a_u", note: "u（A16）が0.90で0、0.966（成功判定のしきい値）で1" },
    { n: "高さの度合い", f: "a_h", note: "胴体の高さが0.12 mで0、0.175 m（成功判定のしきい値）で1" },
    { n: "立っている度合い", f: "alpha", note: "両方を満たすと1。倒れている0〜四脚で立っている1" },
    { n: "報酬の混合", f: "mix", note: "C：αによらない共通の項目、G：起き上がりの項目（倒れている間）、W：歩行の項目（立っている間）。各項目の式はA10〜A13・A16・A17と同じ" },
  ], { x: M, y: 1.15, colN: 2.2, maxW: 5.0, noteX: M + 7.55, noteW: CW - 7.55, k: 0.85, minH: 0.5, noteFs: 12.5 });
  y += 0.08;
  text(s, "指令への追従の4項目（共通）は、胴体の速度に α を掛けて計算する（倒れている間は止まっているとみなす）", { x: M, y, w: CW, h: 0.4, fontSize: 14, bold: true, color: NAVY });
  y += 0.44;
  eqRows(s, [
    { n: "並進速度の追従", f: "u_lin", note: "倒れたまま転がっても、指令への追従にはならない" },
    { n: "旋回の追従", f: "u_ang", note: "倒れたまま回っても、旋回の追従にはならない" },
    { n: "速度追従誤差", f: "u_drift", note: "倒れている間も指令の分だけペナルティを受ける（倒れたままでいる方が得にならない）" },
    { n: "累積ヨー角誤差", f: "u_head", note: "立っている間だけためる（α＝1なら四脚歩行と同じ）。実機で動かした方策の式" },
  ], { x: M, y, colN: 2.2, maxW: 4.8, noteX: M + 7.55, noteW: CW - 7.55, k: 0.92, minH: 0.48, noteFs: 12.5 });
}

// =====================================================================================================
// A23 PPO
// =====================================================================================================
{
  const s = slide("A23 PPOの更新式と学習の設定");
  const y = eqRows(s, [
    { n: "確率の比", f: "p_ratio", note: "π_θ：方策（観測 o_t から行動 a_t を選ぶ確率）。θ_{old}：サンプルを集めたときのパラメータ" },
    { n: "方策の目的関数", f: "p_clip", note: "比を1±εに制限し、1回の更新で方策が変わりすぎないようにする" },
    { n: "アドバンテージ（GAE）", f: "p_gae", note: "その行動が平均よりどれだけ良かったか。V：価値関数（その状態からの割引報酬和の予測）" },
    { n: "損失", f: ["p_loss", "p_bound"], note: "L^V：価値関数の誤差（クリップあり）、H：エントロピー。L^{bound}：行動の平均 μ が±1を超えた分（起き上がり・一つの方策のみ）" },
    { n: "学習率 η", f: "p_lr", note: "更新前後の方策のKLダイバージェンスで調整（初期値10^{−3}、範囲10^{−5}〜10^{−2}）" },
  ], { x: M, y: 1.12, colN: 2.4, maxW: 5.3, noteX: M + 7.85, noteW: CW - 7.85, k: 0.8, minH: 0.44, noteFs: 12 });
  const c1 = 1.95, c2 = 2.35, c3 = 2.9;
  s.addTable(cells([
    [H("項目"), H("四脚歩行"), H("起き上がり・一つの方策"), H("説明")],
    [Bd("ネットワーク"), "3層 128・64・32（ELU）", "3層 256・128・64（ELU）、観測の正規化あり", "方策と価値関数は同じ形の別々のネットワーク。正規化は観測ごとに平均と分散を逐次推定してそろえる"],
    [Bd("価値関数の入力"), "観測＋特権観測", "観測＋特権観測", "特権観測：シミュでしか得られない量（胴体の速度、摩擦・質量・重心など）。価値関数だけが使うので実機では不要"],
    [Bd("行動の標準偏差"), "学習する（初期値0.5）", "0.5に固定", "探索の大きさ。起き上がりでは学習中に大きくなり続けたため固定した"],
    [Bd("係数 c_v・c_e・c_b"), "1.0・0.01・なし", "1.0・0・0.01", "c_v：価値の損失の重み、c_e：探索を続けさせる重み、c_b：行動の平均を±1の内側に戻す重み"],
    [Bd("1イテレーション"), { text: "4096体 × 24周期 ＝ 98,304サンプル。5エポック × 4ミニバッチ、ε＝0.2", options: { colspan: 2 } }, "集めたサンプルを4つに分け、5回繰り返して更新する"],
  ]), tableOpts({ x: M, y: y + 0.1, w: CW, colW: [c1, c2, c3, CW - c1 - c2 - c3], rowH: 0.28, fontSize: 11, margin: [0.02, 0.07, 0.02, 0.07] }));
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
