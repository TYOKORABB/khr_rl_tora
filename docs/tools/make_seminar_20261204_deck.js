// 12/4（金）のゼミの発表のスライド（.pptx）を作る（2026-12-03。同日に 4 回作り直した）。
//
// 本人の指示（12/3、3 回目）:
//  - 目次は「1. 前回までの内容、2. 前回から今回までの成果、3. 4 脚歩行、4. 起き上がり、5. 1 つの方策、6. まとめと課題」。
//  - スライドの動画は拡大できないので大きく。右に実機、左に実機と同じ視点のシミュ（4 脚・起き上がり・1 つの方策のすべて）。
//    → docs/tools/make_seminar_20261204_simreal.py で、同じ方策・同じ始めの姿勢・同じ指令のシミュを実機と時刻をそろえて横に並べた。
//  - 解説は同じ学部の大学生が分かる程度に。PPO・強化学習の説明は要らないが、シード・カリキュラム学習など、この研究で使い始めた言葉は説明する。
//  - 改善の紹介より先に、基本的にどう動かしているか・どう工夫したか・何を変えた / 足したかをまとめる。
//  - 図と表はぱっと見て分かるように簡潔に。研究の中心は情報を増やして解説する。
//  - 見た目は前の版（白い背景・題目の見出し・箇条書き・動画、AI っぽい飾りなし）のまま。
// 本人の指摘（12/3 夜、4 回目。スライド番号は 3 回目の番号）:
//  - 4: 「サーボが弱い日」は一般的な言い方に → 「剛性が低い条件（シミュでは比例ゲイン 5）」と言い換えた（動画の見出しも作り直した）。
//  - 5: 目標角の式の意味が分からない → 数直線の図と「基本姿勢からどれだけ動かすか」の説明を足した。
//  - 6: 観測と報酬関数の中身を、歩行・起き上がり・1 つの方策のすべてに → 本編に観測と報酬の式のページを足した（付録の A2・A3 は本編へ）。
//  - 8: シードで変わる部分の具体例と設定の場所、動画は次のページに移して量を増やす、評価の式と選んだ理由 → 3 枚に分けた。
//  - 10: 何を見て四脚の姿勢になったと判定しているか → 観測と成功の判定のページ。
//  - 11: 報酬とデータ拡張を詳しく → カリキュラム学習と左右反転のページと、報酬のページに分けた。
//  - 12: 比例ゲインの説明、ゲインが変わると何が変わるか、棒グラフの 0.05 rad は何か → 比例ゲインとずれの上限のページを足し、棒グラフの軸と凡例に意味と回数を書いた。
//  - 14: 学習を変えた・長く学習の中身、成功率の分母 → 2 枚に分け、分母（回数）を書いた。
//  - 15: 報酬の式と観測の中身 → 1 つの方策の観測と報酬の式のページを足した。
//  - 枚数が増えても、15 分を超えてもよい（本人）。
// Web で調べた発表の作法（1 枚に 1 つのこと・最初に目次・図は大きく要点だけ文字で・最後にまとめ・ページ番号）も入れた。
// 話すことは発表原稿 docs/Seminar_20261204_script.md から各ページのノートに入れる（原稿を直したら作り直す）。
// 数値の出典は卒論 v20（soturon_ban、git の外）と docs/Seminar_20261204_plan.md・docs/CodeGuide/・experiments/。
// 出力: media/videos/seminar_20261204/ゼミ_20261204_進捗報告.pptx（動画を埋め込む。シミュの機体と実機の動画を含むので
//       git に入れない。どこにもアップロードしない）。動画と静止画は同じフォルダーの clips/（V3b・V5 は make_seminar_20261204_clips.sh）。
//
//   NODE_PATH=<pptxgenjs のある node_modules> node docs/tools/make_seminar_20261204_deck.js

const path = require("path");
const fs = require("fs");
const pptxgen = require("pptxgenjs");
const JSZip = require("jszip");

const ROOT = path.resolve(__dirname, "..", "..");
const CLIP = path.join(ROOT, "media/videos/seminar_20261204/clips");
const FIG = path.join(ROOT, "media/seminar_20261204");
const OUT = path.join(ROOT, "media/videos/seminar_20261204/ゼミ_20261204_進捗報告.pptx");

const INK = "000000", SUB = "404040", NAVY = "1F3864", RED = "C00000", BLUE = "2E75B6", ORANGE = "ED7D31", GRAY = "7F7F7F", LINE = "7F7F7F";
const LIGHT = "BFBFBF", PALE = "DEEAF6", CODEBG = "F2F2F2";
const FONT = "Yu Gothic", MONO = "Courier New";
const N_MAIN = 26;   // 本編の枚数（原稿の「## N.」の数と同じ）

// 話すこと（ノート）は発表原稿 docs/Seminar_20261204_script.md の「## N. 題目」の節を本編 N 枚目に入れる（12/3、原稿とノートを 1 か所に）。
// 「> 」の行（目安の時間）と、番号のない見出し（質疑の準備）から後は入れない。
const SCRIPT = path.join(ROOT, "docs/Seminar_20261204_script.md");
const NOTES = (() => {
  const md = fs.readFileSync(SCRIPT, "utf8");
  const heads = [...md.matchAll(/^## (\d+)\. .*$/gm)];
  const out = {};
  heads.forEach((m, i) => {
    let body = md.slice(m.index + m[0].length, i + 1 < heads.length ? heads[i + 1].index : md.length);
    const stop = body.search(/^## /m);
    if (stop >= 0) body = body.slice(0, stop);
    out[+m[1]] = body.split("\n").filter((l) => l.trim() && !l.startsWith(">")).join("\n");
  });
  for (let n = 1; n <= N_MAIN; n++) if (!out[n]) throw new Error("発表原稿に " + n + " 枚目の節がない");
  if (out[N_MAIN + 1]) throw new Error("発表原稿の節が本編の枚数より多い");
  return out;
})();

const pres = new pptxgen();
pres.layout = "LAYOUT_WIDE"; // 13.333 × 7.5 in
pres.title = "12/4 ゼミ 進捗報告";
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
pres.defineSlideMaster({ title: "PLAIN", background: { color: "FFFFFF" }, objects: [] });

// ---- 道具 ----
const T = (o) => Object.assign({ fontFace: FONT, lang: "ja-JP", isTextBox: true, margin: 0, color: INK, fontSize: 20, valign: "top" }, o);
function text(s, str, o) { s.addText(str, T(o)); }
// 箇条書き。項目は文字列か { t, red, sub, bold }。sub は 1 段下げ
function bullets(s, items, o) {
  const fs0 = o.fontSize || 20;
  const runs = items.map((it, i) => {
    const r = typeof it === "string" ? { t: it } : it;
    return { text: r.t, options: { bullet: r.sub ? { indent: 14 } : { indent: 16 }, indentLevel: r.sub ? 1 : 0, breakLine: i < items.length - 1,
      paraSpaceAfter: o.gap === undefined ? 6 : o.gap, color: r.red ? RED : (r.sub ? SUB : INK), bold: !!(r.red || r.bold), fontSize: r.sub ? fs0 - 2 : fs0 } };
  });
  text(s, runs, o);
}
function head(s, str, x, y, w, o = {}) { text(s, str, Object.assign({ x, y, w, h: 0.42, fontSize: 20, bold: true, color: NAVY }, o)); }
function cover(file) { return "data:image/png;base64," + fs.readFileSync(path.join(CLIP, file)).toString("base64"); }
function video(s, key, x, y, w, h, caption, capSize = 14) {
  s.addMedia({ type: "video", path: path.join(CLIP, key + ".mp4"), cover: cover(key + ".png"), x, y, w, h, objectName: key });
  if (caption) text(s, caption, { x, y: y + h + 0.05, w, h: 0.4, fontSize: capSize, color: SUB, align: "center" });
}
// シミュ（左）と実機（右）を並べた動画（1936 × 640）。横幅いっぱいに置く
const SR_H = CW * 640 / 1936;
function srVideo(s, key, y = 1.12) { video(s, key, M, y, CW, SR_H, null); return y + SR_H; }
function img(s, file, x, y, w, h) { s.addImage({ path: path.join(CLIP, file), x, y, w, h }); }
function slide(sec, title) {
  const s = pres.addSlide({ masterName: "CONTENT", sectionTitle: sec });
  s.addText(title, { placeholder: "title" });
  return s;
}
function rect(s, x, y, w, h, o = {}) {
  s.addShape(pres.shapes.RECTANGLE, { x, y, w, h, fill: { color: o.fill || "FFFFFF" }, line: { color: o.line || LINE, width: o.lw || 1 } });
}
function arrow(s, x1, y1, x2, y2, color = INK, end = true) {
  s.addShape(pres.shapes.LINE, { x: Math.min(x1, x2), y: Math.min(y1, y2), w: Math.abs(x2 - x1), h: Math.abs(y2 - y1),
    flipH: x2 < x1, flipV: y2 < y1, line: { color, width: 1.5, endArrowType: end ? "triangle" : undefined } });
}
// 枠つきの箱。t1 は太字の 1 行目、t2 は 2 行目以降
function box(s, x, y, w, h, t1, t2, o = {}) {
  rect(s, x, y, w, h, o);
  const runs = [{ text: t1, options: { bold: true, fontSize: o.f1 || 17, color: o.c1 || INK, breakLine: !!t2 } }];
  if (t2) runs.push({ text: t2, options: { fontSize: o.f2 || 14, color: SUB } });
  text(s, runs, { x: x + 0.12, y, w: w - 0.24, h, align: o.align || "center", valign: "middle" });
}
// プログラムの行（等幅、灰色の地）
function code(s, str, x, y, w, h, fs = 11) {
  rect(s, x, y, w, h, { fill: CODEBG, line: LIGHT });
  text(s, str, { x: x + 0.12, y, w: w - 0.24, h, fontFace: MONO, fontSize: fs, valign: "middle", lang: "en-US" });
}
function dot(s, x, y, r, color) { s.addShape(pres.shapes.OVAL, { x: x - r, y: y - r, w: 2 * r, h: 2 * r, fill: { color }, line: { color } }); }
const chartBase = (o) => Object.assign({
  catAxisLabelFontFace: FONT, catAxisLabelFontSize: 14, catAxisLabelColor: INK,
  valAxisLabelFontFace: FONT, valAxisLabelFontSize: 12, valAxisLabelColor: SUB,
  valGridLine: { color: "D9D9D9", size: 0.5 }, catGridLine: { style: "none" },
  dataLabelFontFace: FONT, dataLabelFontSize: 14, dataLabelColor: INK,
  titleFontFace: FONT, titleFontSize: 15, titleColor: INK, showTitle: true,
  legendFontFace: FONT, legendFontSize: 13, legendColor: INK,
}, o);
const tableOpts = (o) => Object.assign({ x: M, y: 1.3, w: CW, fontFace: FONT, fontSize: 16, color: INK, border: { type: "solid", pt: 0.75, color: "A6A6A6" },
  fill: { color: "FFFFFF" }, rowH: 0.45, valign: "middle", lang: "ja-JP", margin: [0.04, 0.08, 0.04, 0.08] }, o);
const H = (t) => ({ text: t, options: { bold: true, color: "FFFFFF", fill: { color: NAVY } } });
const Rd = (t) => ({ text: t, options: { bold: true, color: RED } });
const Bd = (t) => ({ text: t, options: { bold: true } });
const G = (t, n) => ({ text: t, options: { colspan: n, bold: true, color: NAVY, fill: { color: PALE } } });   // 表の中の分類の行
const C = (t) => ({ text: t, options: { align: "center" } });

// =====================================================================================================
// 本編（26 枚）
// =====================================================================================================
pres.addSection({ title: "本編" });

// 1 表紙
{
  const s = pres.addSlide({ masterName: "PLAIN", sectionTitle: "本編" });
  text(s, "KHR-3HV の四脚歩行と起き上がりの学習", { x: M, y: 2.2, w: CW, h: 0.9, fontSize: 36, bold: true, color: NAVY, align: "center", valign: "middle" });
  text(s, "進捗報告", { x: M, y: 3.15, w: CW, h: 0.6, fontSize: 24, align: "center", valign: "middle" });
  text(s, "2026 年 12 月 4 日", { x: M, y: 4.6, w: CW, h: 0.45, fontSize: 20, align: "center" });
  text(s, "（所属・氏名）", { x: M, y: 5.15, w: CW, h: 0.45, fontSize: 20, align: "center" });
  s.addNotes(NOTES[1]);
}

// 2 目次
{
  const s = slide("本編", "目次");
  const items = [["前回までの内容", "研究の目的と、前回までにできたこと"], ["前回から今回までの成果", "11/11〜12/3 にやったこと"],
    ["四脚歩行", "どう動かしているか・観測と報酬・シードと評価・シミュと実機"], ["起き上がり", "どう動かしているか・成功の判定・カリキュラム学習と報酬・実機で起きなかった原因・改善"],
    ["1 つの方策", "四脚歩行と起き上がりを 1 つの方策で（仕組み・観測と報酬・シミュと実機）"], ["まとめと課題", ""]];
  items.forEach(([a, b], i) => {
    const y = 1.35 + i * 0.88;
    text(s, `${i + 1}.  ${a}`, { x: M + 0.3, y, w: 5.0, h: 0.5, fontSize: 24, bold: true, valign: "middle" });
    if (b) text(s, b, { x: M + 5.0, y, w: CW - 5.3, h: 0.5, fontSize: 17, color: SUB, valign: "middle" });
  });
  s.addNotes(NOTES[2]);
}

// 3 前回までの内容
{
  const s = slide("本編", "1. 前回までの内容");
  const cw = (CW - 0.4) / 2;
  head(s, "研究の目的", M, 1.2, cw);
  bullets(s, ["二足歩行用のロボット KHR-3HV を、腕を前脚にして四脚で歩かせる（関節 22 個すべてを学習した方策で動かす）",
    "転んでも、自分で起き上がって歩きに戻れるようにする", "シミュレーションの中で強化学習し、学習し直さずに実機で動かす"],
    { x: M, y: 1.7, w: cw, h: 2.4, fontSize: 17 });
  const rx = M + cw + 0.4;
  head(s, "前回までにできたこと", rx, 1.2, cw);
  bullets(s, ["四脚歩行: 実機で計 108 秒、転倒なし（10/13）", "起き上がり: 実機の 1 回目は 4 回とも失敗（11/6）",
    { t: "原因（サーボの中の硬さ）を見つけて対処", sub: true }, { t: "うつ伏せ・仰向け・横向きから起き上がり、そのまま歩行へ（11/9〜11/10）", sub: true }],
    { x: rx, y: 1.7, w: cw, h: 2.4, fontSize: 17 });
  const iw = 4.55, ih = iw * 544 / 960, iy = 4.15;
  img(s, "IMG_sim_walk.png", M + 0.4, iy, iw, ih);
  img(s, "IMG_real_walk.png", W - M - 0.4 - iw, iy, iw, ih);
  arrow(s, M + 0.4 + iw + 0.25, iy + ih / 2, W - M - 0.4 - iw - 0.25, iy + ih / 2);
  text(s, "学習し直さずに\nそのまま使う", { x: M + 0.4 + iw + 0.2, y: iy + ih / 2 - 0.85, w: CW - 2 * iw - 1.2, h: 0.75, fontSize: 15, align: "center", valign: "bottom" });
  text(s, "シミュレーション（Genesis）で学習", { x: M + 0.4, y: iy + ih + 0.04, w: iw, h: 0.35, fontSize: 14, color: SUB, align: "center" });
  text(s, "実機（同じ方策）", { x: W - M - 0.4 - iw, y: iy + ih + 0.04, w: iw, h: 0.35, fontSize: 14, color: SUB, align: "center" });
  s.addNotes(NOTES[3]);
}

// 4 前回から今回までの成果
{
  const s = slide("本編", "2. 前回から今回までの成果（11/11〜12/3）");
  s.addTable([[H("時期"), H("テーマ"), H("やったこと"), H("結果")],
    ["11/13〜11/20", Bd("起き上がり"), "実機で仰向けから起き上がれない日があった。シミュで関節の硬さ（比例ゲイン）を 7 → 5 に下げると同じ失敗が出たので、硬さが低くても起き上がれるように学習を改良",
      { text: [Rd("剛性が低い条件の仰向けの成功 7.8 % → 78.8 %"), { text: "（シミュ、408 回と 816 回の試行）" }] }],
    ["11/20〜11/25", Bd("1 つの方策"), "四脚歩行と起き上がりを 1 つの方策にまとめた（卒論には入れていない、興味の課題）",
      { text: [Rd("実機で、起き上がり → 歩行 → 押されて転んでも起き直す")] }],
    ["11/20〜", Bd("四脚歩行"), "実機の速さと向きを、カメラとマーカーで測り直す準備", "道具と手順はできた（測るのはこれから）"],
    ["12/1", Bd("卒論"), "中間提出の版（61 ページ）", "四脚歩行と、11/10 までの起き上がり"]],
    tableOpts({ colW: [1.75, 1.75, 5.15, CW - 8.65], rowH: [0.5, 1.25, 1.0, 0.75, 0.6], fontSize: 16 }));
  text(s, [{ text: "剛性", options: { bold: true } }, { text: " ＝ サーボの硬さ（目標の角度からずれたときに戻そうとする力の強さ）。シミュでは比例ゲインで表す（18 枚目）" }],
    { x: M, y: 5.55, w: CW, h: 0.45, fontSize: 15, color: SUB });
  text(s, "今日は、3〜5 の各テーマで「どう動かしているか・何を工夫したか」を説明し、シミュと実機の映像を並べて見せる",
    { x: M, y: 6.15, w: CW, h: 0.8, fontSize: 18 });
  s.addNotes(NOTES[4]);
}

// 5 四脚歩行: どう動かしているか
{
  const s = slide("本編", "3. 四脚歩行 ― どう動かしているか");
  const bx = M, bw = 5.6, bh = 0.85, g = 0.27;
  const B = [["観測（122 個の数）", "胴体の傾き・回る速さ／指令／関節の角度と速さ など（7 枚目）"],
    ["方策（ニューラルネットワーク）", "122 個 → 128 → 64 → 32 → 22 個（行動）"],
    ["行動 → 目標角", "目標角 ＝ 基本姿勢の角度 ＋ 0.15 rad × 行動（右下）"],
    ["サーボ（シミュでは PD 制御）", "目標角に向けて関節を動かす → 機体が動く"]];
  B.forEach(([a, b], i) => {
    const y = 1.2 + i * (bh + g);
    box(s, bx, y, bw, bh, a, b, { f1: 16, f2: 13, line: i === 2 ? RED : LINE, lw: i === 2 ? 2 : 1 });
    if (i < 3) arrow(s, bx + bw / 2, y + bh, bx + bw / 2, y + bh + g);
  });
  const yb = 1.2 + 3 * (bh + g) + bh / 2, yt = 1.2 + bh / 2, xr = bx + bw + 0.3;
  arrow(s, bx + bw, yb, xr, yb, INK, false); arrow(s, xr, yb, xr, yt, INK, false); arrow(s, xr, yt, bx + bw, yt);
  text(s, "20 ms\nごとに\nくり返す", { x: xr + 0.08, y: (yt + yb) / 2 - 0.45, w: 0.8, h: 0.9, fontSize: 13, color: SUB });
  bullets(s, ["歩き方はトロット（対角の脚を同時に出す、0.5 秒で 1 周）", { t: "動きの見本は与えない。報酬だけで歩き方を見つける（8 枚目）", bold: true },
    "学習: 4096 体を同時にシミュし、4000 回更新（GPU 1 枚で 73〜89 分）"], { x: M, y: 5.6, w: 6.3, h: 1.4, fontSize: 14, gap: 3 });
  // 右上: 姿勢の図
  const rx = 7.0, rw = W - M - rx, iw = 4.4, ih = iw * 420 / 600, ix = rx + (rw - iw) / 2;
  img(s, "IMG_sim_pose.png", ix, 1.15, iw, ih);
  text(s, "前 →", { x: ix + iw - 0.9, y: 1.2, w: 0.85, h: 0.35, fontSize: 15, bold: true, align: "right" });
  text(s, "後脚（足）", { x: ix + 0.1, y: 1.15 + ih - 0.4, w: 1.6, h: 0.35, fontSize: 13, bold: true });
  text(s, "前脚（腕）", { x: ix + iw - 1.7, y: 1.15 + ih - 0.4, w: 1.6, h: 0.35, fontSize: 13, bold: true, align: "right" });
  text(s, "腕を前脚にし、胴体を 90° 前に倒した基本姿勢", { x: rx, y: 1.2 + ih, w: rw, h: 0.35, fontSize: 13, color: SUB, align: "center" });
  // 右下: 目標角の式の意味
  head(s, "目標角の式の意味（関節 1 つ分）", rx, 4.75, rw, { fontSize: 17, color: RED });
  const nx0 = 7.9, nx1 = 11.9, ny = 5.6, nm = (nx0 + nx1) / 2;
  arrow(s, nx0 - 0.3, ny, nx1 + 0.3, ny, INK, false);
  [[nx0, "行動 −1", "基本姿勢 −0.15 rad"], [nm, "行動 0", "基本姿勢の角度"], [nx1, "行動 +1", "基本姿勢 +0.15 rad"]].forEach(([x, a, b]) => {
    arrow(s, x, ny - 0.1, x, ny + 0.1, INK, false);
    text(s, a, { x: x - 1.0, y: ny - 0.42, w: 2.0, h: 0.3, fontSize: 13, bold: true, align: "center" });
    text(s, b, { x: x - 1.1, y: ny + 0.14, w: 2.2, h: 0.3, fontSize: 12, align: "center" });
  });
  bullets(s, ["方策は角度そのものではなく「基本姿勢からどれだけ動かすか」を出す。行動が 0 なら基本姿勢のまま立つ",
    "行動 1 あたり 0.15 rad（8.6°）。二足の 0.25 から下げた（大きいと学習の始めにすぐ転ぶ）"], { x: rx, y: 6.1, w: rw, h: 0.9, fontSize: 12.5, gap: 2 });
  s.addNotes(NOTES[5]);
}

// 6 四脚歩行: 四脚にするために変えたこと
{
  const s = slide("本編", "3. 四脚歩行 ― 四脚にするために変えたこと");
  s.addTable([[H(""), H("先輩の二足歩行（土台）"), H("本研究の四脚歩行")],
    [Bd("動かす関節"), "脚の 12 個", "全身の 22 個（腕も前脚として使う）"],
    [Bd("姿勢"), "立った姿勢", "胴体を 90° 前に倒した四脚の姿勢"],
    [Bd("観測"), "71 個", "122 個（関節が 22 個になった分・直前 2 回の行動・たまった向きのずれ。次のページ）"],
    [Bd("速さの測り方"), "胴体の座標のまま", { text: [Rd("歩く向きの座標に直す（下）")] }],
    [Bd("報酬"), "二足用", "四脚用に作り直した 18 項（8 枚目）"]],
    tableOpts({ colW: [2.3, 3.6, CW - 5.9], rowH: 0.45, fontSize: 16 }));
  // 座標の図
  const y0 = 4.45;
  text(s, "座標の直し方", { x: M, y: y0, w: 3.0, h: 0.4, fontSize: 18, bold: true, color: NAVY });
  const ax = M + 0.35, ay = y0 + 0.8;
  rect(s, ax + 0.25, ay + 0.1, 0.45, 1.15, { fill: "D9D9D9" });
  arrow(s, ax + 0.475, ay + 0.1, ax + 0.475, ay - 0.3); text(s, "z（上）", { x: ax + 0.55, y: ay - 0.3, w: 0.9, h: 0.3, fontSize: 13 });
  arrow(s, ax + 0.7, ay + 0.68, ax + 1.25, ay + 0.68); text(s, "x（前）", { x: ax + 0.8, y: ay + 0.75, w: 0.9, h: 0.3, fontSize: 13 });
  text(s, "二足", { x: ax, y: ay + 1.35, w: 1.0, h: 0.35, fontSize: 14, bold: true, align: "center" });
  const bx2 = ax + 2.0;
  rect(s, bx2, ay + 0.45, 1.15, 0.45, { fill: "D9D9D9" });
  arrow(s, bx2 + 1.15, ay + 0.675, bx2 + 1.7, ay + 0.675); text(s, "z（前）", { x: bx2 + 1.2, y: ay + 0.3, w: 0.9, h: 0.3, fontSize: 13 });
  arrow(s, bx2 + 0.575, ay + 0.9, bx2 + 0.575, ay + 1.35); text(s, "x（下）", { x: bx2 + 0.65, y: ay + 1.0, w: 0.9, h: 0.3, fontSize: 13 });
  text(s, "四脚（胴体を倒す）", { x: bx2 - 0.2, y: ay + 1.35, w: 2.0, h: 0.35, fontSize: 14, bold: true, align: "center" });
  bullets(s, ["胴体を倒すと、胴体の z 軸（二足では上）が前を向く",
    { t: "胴体の座標のまま報酬を計算すると、前に進むことが「上下に動く」と扱われて罰になり、前に進まない", red: true },
    "そこで、基本姿勢の傾きの分だけ回した座標（歩く向きの座標）で速さを測る", { t: "観測は胴体の座標のまま（実機の IMU と同じにするため）", sub: true }],
    { x: M + 4.6, y: y0 + 0.05, w: CW - 4.6, h: 2.4, fontSize: 16 });
  s.addNotes(NOTES[6]);
}

// 7 四脚歩行: 観測
{
  const s = slide("本編", "3. 四脚歩行 ― 観測（方策に入れる 122 個の数）");
  s.addTable([[H("中身"), H("個数"), H("実機では何から"), H("何のため")],
    ["胴体の回る速さ（角速度）", C("3"), "IMU（ジャイロ）", "揺れや回転を知る"],
    ["重力の向き（胴体から見た下向き）", C("3"), "IMU", "胴体の傾きを知る"],
    ["指令（前後・左右・旋回の速さ）", C("3"), "PC から送る", "どちらへ、どの速さで進むか"],
    ["関節の角度（基本姿勢との差）", C("22"), "サーボが返す角度", "今の姿勢"],
    ["関節の速さ", C("22"), "サーボの角度から計算", "今の動き"],
    ["直前 2 回の行動", C("22 × 2"), "方策が出した値を覚えておく", "目標角が効くまで 1 周期（20 ms）遅れるので、まだ効いていない行動も知らせる"],
    ["1 つ前の関節の速さ", C("22"), "覚えておく", "速さの変わり方（加速度の代わり）"],
    ["歩くリズム（位相の cos・sin）", C("2"), "時計", "0.5 秒で 1 周。どの脚を出す番か"],
    [Rd("たまった向きのずれ"), C("1"), "ジャイロを足し合わせる", "まっすぐ進むため（v25 で追加、9 枚目）"],
    [Bd("計"), { text: "122", options: { bold: true, align: "center" } }, "", ""]],
    tableOpts({ y: 1.2, colW: [3.55, 1.05, 2.85, CW - 7.45], rowH: 0.4, fontSize: 14 }));
  bullets(s, ["胴体の速さ・摩擦・質量・重心は実機で測れないので、方策には入れない（学習のときだけ使う価値関数に入れる）",
    "学習では観測にノイズを足す（角速度 ±0.4 rad/s、関節の角度 ±0.05 rad など）→ 実機のセンサーの誤差に強くする"],
    { x: M, y: 6.0, w: CW, h: 1.0, fontSize: 14, gap: 3 });
  s.addNotes(NOTES[7]);
}

// 8 四脚歩行: 報酬の中身
{
  const s = slide("本編", "3. 四脚歩行 ― 報酬の中身（18 項）");
  text(s, [{ text: "報酬 ＝ Σ（重み × 項）", options: { bold: true } }, { text: "を 20 ms ごとに足す。重みが＋の項は「してほしいこと」、−の項は「してほしくないこと」" }],
    { x: M, y: 1.12, w: CW, h: 0.4, fontSize: 15 });
  const tw = (CW - 0.25) / 2, cols = [1.6, tw - 2.5, 0.9];
  const hd = [H("項目"), H("式（ざっくり）"), H("重み")];
  const r = (a, b, c) => [a, b, C(c)];
  s.addTable([hd, [G("指令どおりに動く", 3)],
    r("速さの追従", "exp(−|指令 − 速さ|² / 0.08)", "+5.0"),
    r("旋回の追従", "exp(−(指令 − 旋回の速さ)² / 0.08)", "+1.0"),
    r("指令からのずれ", "(前後の差)² ＋ (左右の差)² ＋ (旋回の差)²", "−10"),
    r("たまった向きのずれ", "(たまった向きのずれ)²", "−10"),
    r("生存", "1（転ばずにいる間ずっと）", "+0.5"),
    [G("歩き方を作る", 3)],
    r("足上げ", "遊脚の足が目標の高さ（前 1.2・後 2 cm）に近いほど 1", "+1.0"),
    r("膝の曲げ", "遊脚の後脚の膝を、接地中より曲げた量（0.25 rad で 1）", "+1.8"),
    r("位相どおりの接地", "接地がトロットの位相と合っている足の数（0〜4）", "+0.18")],
    tableOpts({ x: M, y: 1.6, w: tw, colW: cols, rowH: 0.34, fontSize: 12 }));
  s.addTable([hd, [G("姿勢を保つ", 3)],
    r("胴体の傾き", "基本姿勢からの傾き²", "−5.0"),
    r("足裏の水平", "後脚の足裏の傾き²（接地中・着地直前）", "−4.5"),
    r("胴体の高さ", "(高さ − 0.195 m)²", "−3.0"),
    r("胴体の揺れ", "(ロール・ピッチの角速度)²", "−0.2"),
    r("上下の速さ", "(上下の速さ)²", "−0.1"),
    [G("機体を守り、滑らかに動く", 3)],
    [Rd("トルクの上限"), Rd("Σ max(|トルク| − 最大の 60 %, 0)²"), { text: "−12", options: { bold: true, color: RED, align: "center" } }],
    r("行動の変化", "Σ(行動 − 1 つ前の行動)²", "−0.02"),
    r("行動の 2 階差分", "Σ(行動 − 2 × 1 つ前 ＋ 2 つ前)²", "−0.01"),
    r("関節の速さ", "Σ(関節の速さ)²", "−0.001"),
    r("トルクの 2 乗", "Σ(トルク)²", "−0.0005")],
    tableOpts({ x: M + tw + 0.25, y: 1.6, w: tw, colW: cols, rowH: 0.34, fontSize: 12 }));
  text(s, "速さ・傾きは歩く向きの座標で測る（前のページ）。重みは 1 秒あたりの点（20 ms ごとに 重み × 0.02 を足す）",
    { x: M, y: 6.62, w: CW, h: 0.35, fontSize: 13, color: SUB });
  s.addNotes(NOTES[8]);
}

// 9 四脚歩行: 報酬で直した問題
{
  const s = slide("本編", "3. 四脚歩行 ― 報酬の工夫（起きた問題と直し方）");
  s.addTable([[H("起きた問題"), H("原因"), H("直し方（版）")],
    ["前に進まない（v1: 0.037 m/s）", "止まっていても報酬がほぼもらえ、動くと罰が増える", "速さの追従の重みを上げ、動きへの罰を弱めた（v3: 0.283 m/s）"],
    [Rd("トルクが最大に張り付く（v2〜v8）"), "届かない目標角を出し続けても、罰がない", Rd("トルクの罰を足した（v9〜。今は最大の 60 % を超えた分）→ v31 の 99 % 点は 58 %")],
    ["足をほとんど上げない（v12 まで）", "足の高さの目標 6 cm を床からの高さで 4 本に当てた。前脚は立つだけで約 10 cm あり、上げると罰になった", "各足の、接地しているときの高さからの持ち上げで測る（v13）"],
    ["横にずれていく（v23）", "向きのずれが少しずつたまる。罰しても、たまった量が方策から見えない", "たまった向きのずれを方策に観測させる（v25）"]],
    tableOpts({ colW: [3.1, 4.75, CW - 7.85], rowH: [0.42, 0.72, 0.72, 0.95, 0.72], fontSize: 15 }));
  bullets(s, ["版は v1〜v31。1 回に 1〜数か所だけ変え、効果を確かめながら進めた",
    { t: "トルクの罰を外して学習し直すと、3 シードとも最大トルクに達した → 欠かせない", red: true },
    "報酬の 27 項を 1 つずつ外して学習し直し、外しても悪くならない 9 項を外した（27 → 18 項、前のページの表）"],
    { x: M, y: 5.15, w: CW, h: 1.8, fontSize: 16, gap: 4 });
  s.addNotes(NOTES[9]);
}

// 10 四脚歩行: シードとは
{
  const s = slide("本編", "3. 四脚歩行 ― シードとは（何が変わるか・どこで決めるか）");
  const lw = 6.85;
  text(s, [{ text: "シード", options: { bold: true, color: RED } }, { text: " ＝ 学習で使う乱数の始まりの値（整数 1 つ）。シードを変えると、学習の中で引く乱数がすべて変わる" }],
    { x: M, y: 1.15, w: lw, h: 0.7, fontSize: 16 });
  s.addTable([[H("シードで変わるもの"), H("四脚歩行（v31）での中身")],
    [Bd("ネットワークの重みの初期値"), "学習の前の方策（でたらめな動き）"],
    [Bd("学習中に試す動き"), "方策の出力に正規分布の乱数を足して動かし、良かった動きを強める"],
    [Bd("体ごとの個体差"), "摩擦 0.1〜1.5 倍、胴体の質量 −0.1〜+0.5 kg、重心 ±2 cm、関節の 0 点 ±0.02 rad"],
    [Bd("指令"), "前後 ±0.3 m/s・左右 ±0.15 m/s・旋回 ±0.5 rad/s から 4 秒ごとに選ぶ"],
    [Bd("押し"), "3 秒ごとに、向きと強さ（最大 1.0 m/s）を選ぶ"],
    [Bd("そのほか"), "観測のノイズ、集めたデータをミニバッチに分ける順番"]],
    tableOpts({ x: M, y: 1.95, w: lw, colW: [2.85, lw - 2.85], rowH: 0.52, fontSize: 13.5 }));
  text(s, "→ 設定が同じでも、シードが違えば別の学習になる（どれだけ違うかは次のページの動画）", { x: M, y: 6.0, w: lw, h: 0.7, fontSize: 15, bold: true });
  const rx = M + lw + 0.35, rw = W - M - rx;
  head(s, "どこで決めているか", rx, 1.15, rw);
  text(s, "① 学習を始めるコマンドで指定する", { x: rx, y: 1.62, w: rw, h: 0.32, fontSize: 13.5 });
  code(s, "python quad/khr_train_quad31.py \\\n    -e khr-quadruped31-s2 --seed 2", rx, 1.97, rw, 0.62);
  arrow(s, rx + rw / 2, 2.62, rx + rw / 2, 2.86);
  text(s, "② khr_train_quad31.py の 564 行目で Genesis に渡す", { x: rx, y: 2.9, w: rw, h: 0.32, fontSize: 13.5 });
  code(s, "gs.init(backend=gs.gpu, ...,\n        seed=args.seed)", rx, 3.25, rw, 0.62);
  arrow(s, rx + rw / 2, 3.9, rx + rw / 2, 4.14);
  text(s, "③ Genesis が乱数の種をまとめて決める", { x: rx, y: 4.18, w: rw, h: 0.32, fontSize: 13.5 });
  code(s, "random.seed(seed)\nnp.random.seed(seed)\ntorch.manual_seed(seed)\ntorch.cuda.manual_seed_all(seed)", rx, 4.53, rw, 1.05);
  text(s, "Python・NumPy・PyTorch の種。左の表の乱数は、すべてここで決まった種から出る。v31 はシード 1・2・3 で学習し、実機で動かしたのはシード 2",
    { x: rx, y: 5.7, w: rw, h: 0.9, fontSize: 13, color: SUB });
  s.addNotes(NOTES[10]);
}

// 11 四脚歩行: シードで学習がどう変わるか（動画）
{
  const s = slide("本編", "3. 四脚歩行 ― シードを変えると学習がどう変わるか");
  text(s, "シードだけが違う 3 本（左からシード 1・2・3）を、学習の途中と最後で並べた（同じ指令・同じ押し、シミュ 29 秒）",
    { x: M, y: 1.08, w: CW, h: 0.35, fontSize: 14, color: SUB });
  const vw = 10.6, vh = vw * 880 / 1920, vx = (W - vw) / 2;
  video(s, "V3b_seeds", vx, 1.45, vw, vh, null);
  const ly = 1.45 + vh + 0.06, hw = CW / 2;
  [["① 100 回目・左旋回: 回れるのはシード 2 だけ", "③ 300 回目・前進: 歩き出したのはシード 1 だけ"],
    ["④ 400 回目・押し: シード 1 が多く転ぶ（測定 3 回の合計 37・7・16 回）", "⑨ 完成: 速さはほぼ同じ、後脚の幅は 8.0・4.4・6.7 cm"]].forEach((row, i) => {
    row.forEach((t, j) => text(s, t, { x: M + j * hw, y: ly + i * 0.27, w: hw - 0.1, h: 0.27, fontSize: 13 }));
  });
  s.addNotes(NOTES[11]);
}

// 12 四脚歩行: 評価のしかた
{
  const s = slide("本編", "3. 四脚歩行 ― 評価のしかた（指標の式と 2σ の判定）");
  text(s, [{ text: "測る条件: ", options: { bold: true } }, { text: "学習した方策で 128 体を前進 0.3 m/s の指令で 12 秒動かし、最初の 2 秒を除いた 10 秒を測る。乱数を変えて 3 回。個体差は関節の 0 点のずれだけ、観測ノイズなし（版の間で条件をそろえる）" }],
    { x: M, y: 1.1, w: CW, h: 0.7, fontSize: 14 });
  const lw = 7.45;
  s.addTable([[H("指標"), H("式"), H("なぜ選んだか")],
    [Bd("前進の速さ"), "進んだ距離 ÷ 10 秒（向きは測り始めの 1 秒の進み方）", "指令どおりの速さで進めるか"],
    [Bd("横ずれ"), "横へのずれ ÷ 進んだ距離 × 100 %", "実機で、まっすぐ進まずにずれていく問題があった"],
    [Bd("トルクの 99 % 点"), "|トルク| ÷ 最大トルク を全関節・全時刻で並べた 99 % 点", "サーボが上限に張り付かないか（最大値は一瞬の値で揺れるので 99 % 点）"],
    [Bd("転倒"), "転んだ体の数", "0 でないと、速さ・横ずれは信用しない"]],
    tableOpts({ x: M, y: 1.9, w: lw, colW: [1.6, 3.0, lw - 4.6], rowH: [0.4, 0.62, 0.62, 0.75, 0.5], fontSize: 13 }));
  text(s, [{ text: "報酬の合計では比べない: ", options: { bold: true, color: RED } }, { text: "版ごとに項と重みが変わるので比べられない。報酬が高くても、報酬の抜け道で稼いでいることがある" }],
    { x: M, y: 5.05, w: lw, h: 0.75, fontSize: 14 });
  text(s, "1 つの版は 3 シードで学習し、3 シードの平均をその版の値にする", { x: M, y: 5.9, w: lw, h: 0.4, fontSize: 14 });
  // 右: 2σ の判定
  const rx = M + lw + 0.35, rw = W - M - rx;
  head(s, "2σ の判定", rx, 1.9, rw);
  const ly = 2.95, l0 = rx + 0.1, l1 = rx + rw - 0.1, c0 = rx + rw * 0.42, half = rw * 0.24;
  s.addShape(pres.shapes.RECTANGLE, { x: c0 - half, y: ly - 0.16, w: 2 * half, h: 0.32, fill: { color: PALE }, line: { color: PALE } });
  arrow(s, l0, ly, l1, ly, INK, false);
  arrow(s, c0, ly - 0.16, c0, ly + 0.16, INK, false);
  text(s, "±2σ（シードによるばらつき）", { x: c0 - 1.4, y: ly - 0.5, w: 2.8, h: 0.3, fontSize: 12, align: "center", color: BLUE, bold: true });
  text(s, "比べる相手の平均", { x: c0 - 1.0, y: ly + 0.2, w: 2.0, h: 0.3, fontSize: 12, align: "center" });
  dot(s, l1 - 0.35, ly, 0.08, RED);
  text(s, "新しい版\n→ 差あり", { x: l1 - 1.15, y: ly + 0.15, w: 1.3, h: 0.5, fontSize: 12, align: "right", color: RED, bold: true });
  bullets(s, ["σ ＝ 同じ設定でシードだけ変えて学習したときの、指標の標準偏差（v23 を 4 シード）",
    "差が 2σ を超えたときだけ「良くなった / 悪くなった」。超えなければ「区別できない」",
    "2σ の大きさ: 速さ 0.010 m/s、横ずれ 4.4 pt、トルクの 99 % 点 1.7 pt",
    "シードの違いだけで 2σ を超えるのは、ばらつきが正規分布なら約 5 %",
    { t: "シード 1 の値と 3 シードの平均を比べると、18 版のうち 13 版で、どれかの指標が 2σ を超えてずれた → 1 シードでは判断しない", red: true }],
    { x: rx, y: 3.6, w: rw, h: 3.4, fontSize: 13, gap: 3 });
  s.addNotes(NOTES[12]);
}

// 13 四脚歩行: シミュと実機
{
  const s = slide("本編", "3. 四脚歩行 ― シミュと実機");
  const y = srVideo(s, "SR_walk");
  bullets(s, ["同じ方策・同じ指令の列（足踏み → 前進 0.1 → 0.2 → 0.3 m/s → 足踏み）。どちらも機体の横から",
    "実機でもシミュと同じトロットで歩く。10/13 は計 108 秒、転倒なし",
    { t: "実機はシミュより遅い（11/10 に動画から測った前進 0.18〜0.19 m/s、シミュの約 8 割）。向きも少しずつ変わる → カメラとマーカーで測り直す準備をした", red: true }],
    { x: M, y: y + 0.15, w: CW, h: 7.0 - y - 0.15, fontSize: 16, gap: 4 });
  s.addNotes(NOTES[13]);
}

// 14 起き上がり: どう動かしているか
{
  const s = slide("本編", "4. 起き上がり ― どう動かしているか");
  text(s, "転んだ姿勢から四脚の姿勢に戻る。学習のしくみは四脚歩行と同じで、違いは次のとおり",
    { x: M, y: 1.12, w: CW, h: 0.6, fontSize: 17 });
  s.addTable([[H(""), H("四脚歩行"), H("起き上がり")],
    [Bd("始めの姿勢"), "いつも四脚の姿勢", "転んだ姿勢の一覧から選ぶ（機体をいろいろな向きで床に落として集めた 2 万個）"],
    [Bd("転んだら"), "そこで終わり", "続ける（1 回 8 秒）"],
    [Bd("観測"), "122 個", "184 個（指令はなく、過去 4 回分を入れる。次のページ）"],
    [Bd("行動 → 目標角"), "基本姿勢 ＋ 0.15 rad × 行動", "行動 ±1 で可動域の端の近くまで。ただし 1 回に 0.03 rad まで、今の角度から 0.08 rad（ずれの上限）まで"],
    [Bd("比例ゲイン（硬さ）"), "25", "5〜10 の乱数（実機は 7 前後に当たる。18 枚目）"],
    [Bd("成功"), "―", { text: [Rd("四脚の姿勢で 1 秒止まる（8 秒以内、次のページ）")] }]],
    tableOpts({ y: 1.75, colW: [2.3, 2.9, CW - 5.2], rowH: [0.4, 0.6, 0.4, 0.4, 0.6, 0.4, 0.4], fontSize: 14.5 }));
  const y0 = 6.0, bw = 3.5, bh = 0.85, gp = (CW - 3 * bw) / 2;
  text(s, "実機での流れ", { x: M, y: y0 - 0.4, w: 3, h: 0.36, fontSize: 16, bold: true, color: NAVY });
  box(s, M, y0, bw, bh, "起き上がりの方策", "転んだ姿勢から動かす", { f1: 16, f2: 13 });
  box(s, M + bw + gp, y0, bw, bh, "目標角を固定", "四脚の姿勢が 0.1 秒続いたら", { f1: 16, f2: 13 });
  box(s, M + 2 * (bw + gp), y0, bw, bh, "歩行の方策に切り替え", "そのまま歩き出す", { f1: 16, f2: 13 });
  arrow(s, M + bw, y0 + bh / 2, M + bw + gp, y0 + bh / 2); arrow(s, M + 2 * bw + gp, y0 + bh / 2, M + 2 * (bw + gp), y0 + bh / 2);
  s.addNotes(NOTES[14]);
}

// 15 起き上がり: 観測と成功の判定
{
  const s = slide("本編", "4. 起き上がり ― 観測（184 個）と成功の判定");
  const lw = 5.45;
  head(s, "観測（方策に入れる 184 個の数）", M, 1.12, lw, { fontSize: 17 });
  s.addTable([[H("中身"), H("個数")],
    ["胴体の回る速さ（ジャイロ）", C("3")], ["重力の向き（IMU）", C("3")], ["関節の角度（基本姿勢との差）", C("22")],
    ["関節の速さ（角度の差から計算）", C("22")], ["前に送った目標角（基本姿勢との差）", C("22")],
    ["過去 4 回分の、角速度・重力・関節の角度", C("28 × 4")], [Bd("計"), { text: "184", options: { bold: true, align: "center" } }]],
    tableOpts({ x: M, y: 1.58, w: lw, colW: [lw - 1.15, 1.15], rowH: 0.38, fontSize: 13.5 }));
  bullets(s, ["指令と歩くリズムはない（起き上がるだけ）", "過去 4 回分（80 ms）を入れて、動きの流れも分かるようにする",
    "ノイズと IMU の取り付けの傾き（0〜3°）を入れて学習する"], { x: M, y: 4.8, w: lw, h: 1.5, fontSize: 13.5, gap: 3 });
  const rx = M + lw + 0.35, rw = W - M - rx;
  head(s, "成功の判定（5 つが 1 秒続く。8 秒以内）", rx, 1.12, rw, { fontSize: 17, color: RED });
  s.addTable([[H("条件"), H("しきい値"), H("実機では")],
    [Bd("胸の向き u（下）"), "u > 0.966（四脚の向きから 15° 以内）", "IMU の重力の向き"],
    [Bd("関節の角度"), "22 個すべてが基本姿勢から 0.3 rad（17°）以内", "サーボの角度"],
    [Bd("胴体の高さ"), "0.175 m 以上", "関節の角度と重力の向きから計算（順運動学）"],
    [Bd("床に触れる所"), "手足の先（前腕の先・足）だけ", "測れないので使わない"],
    [Bd("胴体の回る速さ"), "0.5 rad/s 未満（止まっている）", "ジャイロ"]],
    tableOpts({ x: rx, y: 1.58, w: rw, colW: [1.6, 2.75, rw - 4.35], rowH: [0.38, 0.5, 0.5, 0.5, 0.45, 0.45], fontSize: 12.5 }));
  // u の数直線
  const uy = 5.25, u0 = rx + 0.45, u1 = rx + rw - 0.45, ux = (u) => u0 + (u + 1) / 2 * (u1 - u0);
  text(s, "u ＝ 重力の向きの成分（胸が真下で +1）", { x: rx, y: 4.6, w: rw, h: 0.3, fontSize: 13, bold: true });
  arrow(s, u0, uy, u1, uy, INK, false);
  [[-1, "−1", "仰向け"], [0, "0", "横向き"], [1, "+1", "うつ伏せ・四脚"]].forEach(([u, a, b]) => {
    arrow(s, ux(u), uy - 0.1, ux(u), uy + 0.1, INK, false);
    text(s, a, { x: ux(u) - 0.5, y: uy + 0.13, w: 1.0, h: 0.26, fontSize: 12, align: "center" });
    text(s, b, { x: ux(u) - 0.9, y: uy + 0.38, w: 1.8, h: 0.28, fontSize: 12, bold: true, align: "center" });
  });
  s.addShape(pres.shapes.RECTANGLE, { x: ux(0.966), y: uy - 0.12, w: ux(1) - ux(0.966), h: 0.24, fill: { color: RED }, line: { color: RED } });
  text(s, "成功は 0.966 より上", { x: ux(1) - 2.2, y: uy - 0.42, w: 2.2, h: 0.28, fontSize: 12, color: RED, bold: true, align: "right" });
  text(s, "実機では、四脚の姿勢の条件が 0.1 秒続いたら目標角を固定し、歩行の方策に切り替える",
    { x: M, y: 6.5, w: CW, h: 0.45, fontSize: 14, color: SUB });
  s.addNotes(NOTES[15]);
}

// 16 起き上がり: カリキュラム学習と左右反転
{
  const s = slide("本編", "4. 起き上がり ― 工夫 ①: カリキュラム学習と左右反転のデータ拡張");
  const lw = 6.25;
  head(s, "カリキュラム学習", M, 1.12, lw);
  text(s, "やさしい姿勢から順に練習させる方法。いきなり仰向けからだと、成功する経験がほとんどなく、報酬から学べない",
    { x: M, y: 1.55, w: lw, h: 0.75, fontSize: 15 });
  const L = [["L0", "四脚の近く"], ["L1", "ほぼうつ伏せ\n（u ≥ 0.9）"], ["L2", "斜めまで\n（u ≥ 0.5）"], ["L3", "横向き・仰向け\n歩行中の転倒"]];
  const sw = 1.45, sg = 0.15, sh = 0.95;
  L.forEach(([a, b], i) => {
    const x = M + i * (sw + sg), y = 3.75 - i * 0.42;
    box(s, x, y, sw, sh, a, b, { f1: 16, f2: 11, line: i === 3 ? RED : LINE, lw: i === 3 ? 2 : 1 });
    if (i < 3) arrow(s, x + sw, y + sh / 2, x + sw + sg, y + sh / 2 - 0.42);
  });
  bullets(s, ["次の段階へ上がる条件: 今の段階の直近 2000 回で、最後の 1 秒に立っていた割合が 75 % 以上",
    "混ぜ方: 今の段階 70 %、L0 15 %、合格した段階 15 %（できたことを忘れないように）",
    "始めの姿勢の一覧: 機体をいろいろな向き・関節の形で床に落とし、2.5 秒落ち着かせた 2 万個（8 割を学習、2 割を評価に使う）"],
    { x: M, y: 4.85, w: lw, h: 2.15, fontSize: 13.5, gap: 3 });
  const rx = M + lw + 0.4, rw = W - M - rx;
  head(s, "左右反転のデータ拡張", rx, 1.12, rw);
  const bw2 = 2.35;
  box(s, rx, 1.65, bw2, 0.85, "集めた経験", "（観測・行動）", { f1: 15, f2: 12 });
  box(s, rx + rw - bw2, 1.65, bw2, 0.85, "左右を入れ替えた経験", "鏡に映した動き", { f1: 14, f2: 12 });
  arrow(s, rx + bw2, 2.075, rx + rw - bw2, 2.075);
  text(s, "左右反転", { x: rx + bw2, y: 1.72, w: rw - 2 * bw2, h: 0.3, fontSize: 12, align: "center", color: SUB });
  box(s, rx, 2.85, rw, 0.5, "元と合わせて 2 倍のデータで方策を更新", null, { f1: 14, line: RED, lw: 2 });
  arrow(s, rx + bw2 / 2, 2.5, rx + bw2 / 2, 2.85); arrow(s, rx + rw - bw2 / 2, 2.5, rx + rw - bw2 / 2, 2.85);
  bullets(s, ["機体は左右対称なので、鏡に映した動きも正しい動き。反転した経験も同じ報酬・同じ価値として学ぶ",
    "入れ替え方: 左右の関節を入れ替える（左肩 ↔ 右肩）。ロール・ヨーの関節は角度の符号を反転し、ピッチはそのまま。重力の向きと角速度も鏡に映した向きに直す",
    "ねらい: 前の版で、左が下の横倒しから起き上がれないなど、左右の得意・不得意が出た",
    "実機で動かすときは何もしない（方策は 1 つのまま）"], { x: rx, y: 3.55, w: rw, h: 3.45, fontSize: 13.5, gap: 4 });
  s.addNotes(NOTES[16]);
}

// 17 起き上がり: 報酬の中身
{
  const s = slide("本編", "4. 起き上がり ― 工夫 ②: 報酬の中身（10 項）");
  const lw = 5.0;
  // 胸の向き u と、入る点（式から計算）
  const us = [], up = [], gh = [], gp = [];
  const sig = (x) => 1 / (1 + Math.exp(-x));
  for (let i = 0; i <= 40; i++) {
    const u = -1 + i * 0.05;
    us.push(u.toFixed(1).replace("-", "−"));
    up.push(((u + 1) / 2) ** 2); gh.push(sig((u - 0.7) / 0.05)); gp.push(sig((u - 0.9) / 0.03));
  }
  s.addChart(pres.charts.LINE, [{ name: "① 胸の向きの点", labels: us, values: up }, { name: "② 高さの点が入る割合", labels: us, values: gh },
    { name: "③ 姿勢の点が入る割合", labels: us, values: gp }], chartBase({
    x: M, y: 1.15, w: lw, h: 3.75, chartColors: [BLUE, ORANGE, "404040"], lineSize: 2, lineDataSymbol: "none",
    valAxisMinVal: 0, valAxisMaxVal: 1, valAxisMajorUnit: 0.25, catAxisLabelFrequency: 10, catAxisLabelFontSize: 12,
    showLegend: true, legendPos: "b", legendFontSize: 12,
    showCatAxisTitle: true, catAxisTitle: "胸の向き u（仰向け −1・横向き 0・四脚 +1）", catAxisTitleFontSize: 12, catAxisTitleColor: SUB, catAxisTitleFontFace: FONT,
    title: "胸の向きと、もらえる点", titleFontSize: 14 }));
  bullets(s, ["胸が下を向く（u が大きくなる）につれて、入る点が順に増える",
    { t: "→ 寝返り → 胴体を持ち上げる → 姿勢を整えて止まる、の順に覚える", red: true },
    "仰向けのまま腰を上げても、高さの点は入らない"], { x: M, y: 5.05, w: lw, h: 1.9, fontSize: 13.5, gap: 3 });
  const rx = M + lw + 0.3, rw = W - M - rx, cols = [1.7, rw - 2.4, 0.7];
  const r = (a, b, c) => [a, b, C(c)];
  s.addTable([[H("項目"), H("式（ざっくり）"), H("重み")],
    [G("① 胸を下に向ける", 3)],
    r("胸の向き", "((u + 1) / 2)²: 仰向け 0、横向き 0.25、四脚 1", "+1.0"),
    [G("② 胴体を持ち上げる", 3)],
    r("高さ", "胴体と胸の高さ（うつ伏せ 0 → 立った姿勢 1）。胸が下（u > 0.7）のときだけ", "+2.0"),
    [G("③ 四脚の姿勢で止まる", 3)],
    r("姿勢", "関節が基本姿勢に近いほど 1（exp(−ずれ² の平均 / 0.25²)）。u > 0.9 で胴体が 0.15 m より上のときだけ", "+2.0"),
    r("成功", "成功の条件を満たし、止まっているほど 1", "+3.0"),
    [G("ずるを防ぐ・機体を守る", 3)],
    r("床に触れる所", "胴体が上がったあと、手足の先以外で床に触れている部位の数", "−1.0"),
    [Rd("トルクの上限"), Rd("Σ max(|トルク| ÷ 最大 − 0.6, 0)²（胸が下を向くまでは 0.85）"), { text: "−10", options: { bold: true, color: RED, align: "center" } }],
    r("可動域の端", "端から 0.03 rad 以内にある関節の数", "−5.0"),
    r("関節の速さの上限", "Σ max(|関節の速さ| − 6 rad/s, 0)", "−0.5"),
    r("立ったあとの揺れ", "立っている間の目標角の動き²（立ったあとに揺れないように）", "−2.0"),
    r("行動の変化", "Σ(行動 − 1 つ前の行動)²", "−0.005")],
    tableOpts({ x: rx, y: 1.15, w: rw, colW: cols, rowH: 0.33, fontSize: 12 }));
  s.addNotes(NOTES[17]);
}

// 18 起き上がり: 比例ゲインとずれの上限
{
  const s = slide("本編", "4. 起き上がり ― 比例ゲインとずれの上限（関節の力の決まり方）");
  const lw = 6.25;
  head(s, "比例ゲイン ＝ 関節の硬さ", M, 1.12, lw);
  rect(s, M, 1.58, lw, 0.72, { line: RED, lw: 2 });
  text(s, "トルク ＝ 比例ゲイン ×（目標角 − 今の角度）− 微分ゲイン × 角速度", { x: M + 0.12, y: 1.58, w: lw - 0.24, h: 0.72, fontSize: 13.5, bold: true, valign: "middle" });
  bullets(s, ["目標角からずれるほど、戻す力が大きくなる（ばねと同じ）。比例ゲインはばねの硬さ [N·m/rad]",
    "大きい → 少しのずれで大きな力。重さや床に負けずに目標角に届く", "小さい → 力が足りない。動きが遅れ、重さや床に押されると目標角に届かない",
    "歩行の学習は 25、起き上がりは 5〜10 の乱数。実機は 7 前後に当たる（次のページ）。実機のサーボの硬さは「剛性」と呼ぶ"],
    { x: M, y: 2.42, w: lw, h: 2.2, fontSize: 13.5, gap: 3 });
  text(s, "比例ゲインだけ変えたときの今の方策（シミュ、仰向け 136 回 × 3 シード）", { x: M, y: 4.68, w: lw, h: 0.32, fontSize: 12, bold: true });
  s.addTable([[H("比例ゲイン"), H("仰向けの成功"), H("寝返りの時間（中央値）")],
    [C("7（学習の中心）"), C("98.5〜100 %"), C("3.2〜3.4 秒")], [C("6"), C("73.5〜86.0 %"), C("3.9〜4.0 秒")],
    [C("5"), { text: "2.9〜12.5 %", options: { bold: true, color: RED, align: "center" } }, C("5.1〜5.4 秒")], [C("4"), C("0 %"), C("7.1〜7.3 秒")]],
    tableOpts({ x: M, y: 5.02, w: lw, colW: [1.9, 2.0, lw - 3.9], rowH: 0.34, fontSize: 13 }));
  const rx = M + lw + 0.4, rw = W - M - rx;
  head(s, "ずれの上限（起き上がりだけ）", rx, 1.12, rw);
  bullets(s, ["目標角を「今の角度 ± ずれの上限」の中に収める",
    "ねらい: 床に押さえられて動けない関節で、目標角だけが先へ進み、トルクが最大に張り付くのを防ぐ",
    { t: "その代わり、出せる力は「比例ゲイン × ずれの上限」まで", red: true },
    "11/9 までは 0.05 rad（学習と同じ）。11/9 から 0.08 rad"], { x: rx, y: 1.6, w: rw, h: 2.5, fontSize: 13.5, gap: 4 });
  text(s, "出せる力の目安 ＝ 比例ゲイン × ずれの上限 [N·m]", { x: rx, y: 4.2, w: rw, h: 0.32, fontSize: 12.5, bold: true });
  s.addTable([[H("比例ゲイン"), H("0.05 rad"), H("0.08 rad")],
    [C("25（歩行の学習の値）"), C("1.25"), C("2.0")],
    [C("7（実機に相当）"), { text: "0.35", options: { bold: true, color: RED, align: "center" } }, { text: "0.56", options: { bold: true, color: BLUE, align: "center" } }],
    [C("5（剛性が低い条件）"), C("0.25"), C("0.40")]],
    tableOpts({ x: rx, y: 4.55, w: rw, colW: [2.3, (rw - 2.3) / 2, (rw - 2.3) / 2], rowH: 0.36, fontSize: 13 }));
  bullets(s, ["実機は 0.35 では起き上がれず、0.56 で起き上がった（次のページ）", "積が同じなら成功もほぼ同じ（4 × 0.10 と 5 × 0.08）"],
    { x: rx, y: 6.1, w: rw, h: 0.9, fontSize: 13, gap: 2 });
  s.addNotes(NOTES[18]);
}

// 19 起き上がり: 実機で起き上がれなかった原因と対処
{
  const s = slide("本編", "4. 起き上がり ― 実機で起き上がれなかった原因と対処");
  const lw = 6.0;
  bullets(s, ["1 回目（11/6）: シミュでは同じ姿勢から 64/64 成功 → 実機は 4 回とも失敗", { t: "肩が回りきらず、腕が体の下に入らない", sub: true },
    "原因を切り分けた",
    { t: "電源の電圧: 12 V を保っていた → 主な原因ではない", sub: true },
    { t: "サーボの保護機能（働くと数秒で電流が半分ほどに落ちる）: 落ちていない → 主な原因ではない", sub: true },
    { t: "止まった肩の電流が「目標角と今の角度のずれ」に比例 → 力は「硬さ × ずれ」で決まる", sub: true },
    { t: "シミュの比例ゲインを 25 → 7 にすると、11/9 の実機の結果をほぼ再現できた（右）", red: true }],
    { x: M, y: 1.15, w: lw, h: 4.2, fontSize: 15, gap: 4 });
  const rx = M + lw + 0.3, rw = W - M - rx;
  const L = ["ずれの上限 0.05 rad\n試行 8 秒", "ずれの上限 0.05 rad\n試行 16 秒", "ずれの上限 0.08 rad\n試行 8 秒"];
  s.addChart(pres.charts.BAR, [{ name: "実機（各 4 回）", labels: L, values: [0, 50, 100] },
    { name: "シミュ・比例ゲイン 25（各 80 回）", labels: L, values: [100, 100, 100] },
    { name: "シミュ・比例ゲイン 7（各 80 回）", labels: L, values: [0, 47.5, 97.5] }], chartBase({
    x: rx, y: 1.1, w: rw, h: 3.95, barDir: "col", chartColors: ["404040", LIGHT, BLUE], showValue: true, dataLabelPosition: "outEnd", dataLabelFormatCode: "0",
    valAxisMinVal: 0, valAxisMaxVal: 115, valAxisMajorUnit: 25, showLegend: true, legendPos: "b", legendFontSize: 12, catAxisLabelFontSize: 12, dataLabelFontSize: 12,
    title: "うつ伏せから四脚の姿勢になった割合 [%]（11/9、同じ方策）" }));
  text(s, "ずれの上限 ＝ 目標角を今の角度から離せる幅（前のページ）。シミュは実機の始めの姿勢 20 個 × 4 回",
    { x: rx, y: 5.05, w: rw, h: 0.4, fontSize: 12, color: SUB });
  text(s, "対処", { x: M, y: 5.45, w: 2, h: 0.36, fontSize: 17, bold: true, color: NAVY });
  bullets(s, ["① ずれの上限を 0.05 → 0.08 rad に広げる（学習し直さずに、11/9 はうつ伏せから 8/8 成功）",
    "② 比例ゲインを 5〜10 の乱数にして学習し直す　③ 四脚の姿勢になったら目標角を固定（立ったあとの揺れを止める）",
    { t: "→ 11/10: 仰向け・横向きからも起き上がり、そのまま歩行へ", red: true }], { x: M, y: 5.83, w: CW, h: 1.2, fontSize: 14.5, gap: 2 });
  s.addNotes(NOTES[19]);
}

// 20 起き上がり: シミュと実機
{
  const s = slide("本編", "4. 起き上がり ― シミュと実機");
  const y = srVideo(s, "SR_getup");
  bullets(s, ["実機の記録（関節の角度と胴体の傾き）から、同じ始めの姿勢をシミュに置いた。比例ゲインは実機に合わせて 7",
    "寝返り → 胸を持ち上げる → 四脚の姿勢、の順はシミュと実機で同じ",
    { t: "四脚の姿勢になるまで: シミュ 5.0 秒、実機 4.3 秒。そのあと目標角を固定して止まる", red: true }],
    { x: M, y: y + 0.15, w: CW, h: 7.0 - y - 0.15, fontSize: 16, gap: 4 });
  s.addNotes(NOTES[20]);
}

// 21 起き上がり: 剛性が低い条件
{
  const s = slide("本編", "4. 起き上がり ― 前回からの改善 ①: 剛性が低い条件で起きること");
  bullets(s, ["11/13 の実機: 仰向けから 5 回とも起き上がれなかった（11/10 は成功）。寝返りに 5〜7 秒かかるか、寝返りできなかった",
    "シミュで比例ゲインを 7 → 5 に下げると、同じ形で失敗する（寝返りが遅れ、8 秒の中で成功の条件がそろわない）",
    { t: "→ 比例ゲイン 5 を「剛性が低い条件」とし、ここでも起き上がれるように学習を変える（実機の原因が本当に剛性かは、まだ分からない）", red: true }],
    { x: M, y: 1.12, w: CW, h: 1.65, fontSize: 15, gap: 4 });
  const vh = CW * 504 / 1920;
  video(s, "V5_weak_day", M, 2.6, CW, vh, null);
  text(s, "シミュ。同じ仰向けの姿勢で 8 回ずつ動かした成功: 左 8/8、中 0/8、右 7/8（右は次のページの新しい方策）",
    { x: M, y: 2.6 + vh + 0.08, w: CW, h: 0.4, fontSize: 15, color: SUB });
  s.addNotes(NOTES[21]);
}

// 22 起き上がり: 学習で変えたことと結果
{
  const s = slide("本編", "4. 起き上がり ― 前回からの改善 ②: 学習で変えたことと結果");
  const lw = 7.0;
  head(s, "学習で変えたこと（1 つずつ足して確かめた）", M, 1.1, lw, { fontSize: 17 });
  const St = [["今の方策（11/10 の実機で使用）", "比例ゲイン 5〜10 の乱数（全関節に同じ値）、通算 6000 回学習", "7.8 %", "32/408 回"],
    ["① 比例ゲインを関節ごとに別々に引く", "実機のサーボは 1 個ずつ硬さが違うため", "27.9 %", "228/816 回"],
    ["② ＋ 範囲を 4〜9 に下げる", "今の方策は範囲の下の端（5）で急に失敗していた。①②は今の方策から 1500 回", "53.9 %", "440/816 回"],
    ["③ ＋ 長く学習（同じ設定でさらに 1500 回）", "②はまだ伸びきっていなかった。通算 9000 回 → 新しい方策", "78.8 %", "643/816 回"]];
  const sy = 1.58, sh = 0.88, sgap = 0.2;
  St.forEach(([a, b, p, n], i) => {
    const y = sy + i * (sh + sgap), last = i === 3;
    rect(s, M, y, lw, sh, { line: last ? RED : LINE, lw: last ? 2 : 1 });
    text(s, [{ text: a, options: { bold: true, fontSize: 14.5, breakLine: true } }, { text: b, options: { fontSize: 12, color: SUB } }],
      { x: M + 0.12, y, w: lw - 1.75, h: sh, valign: "middle" });
    text(s, [{ text: p, options: { bold: true, fontSize: 18, color: last ? RED : INK, breakLine: true } }, { text: n, options: { fontSize: 11.5, color: SUB } }],
      { x: M + lw - 1.6, y, w: 1.5, h: sh, align: "right", valign: "middle" });
    if (i < 3) arrow(s, M + 0.5, y + sh, M + 0.5, y + sh + sgap);
  });
  text(s, "参考: 今の方策を、設定を変えずに 1500 回続けただけでは 17.2 %（70/408 回）→ 長さだけの効果ではない",
    { x: M, y: sy + 4 * sh + 3 * sgap + 0.08, w: lw, h: 0.45, fontSize: 13 });
  const rx = M + lw + 0.3, rw = W - M - rx;
  const L = ["普段（比例ゲイン 7）", "剛性が低い条件（5）"];
  s.addChart(pres.charts.BAR, [{ name: "今の方策（3 シード、408 回）", labels: L, values: [99.0, 7.8] },
    { name: "新しい方策（6 シード、816 回）", labels: L, values: [99.3, 78.8] }], chartBase({
    x: rx, y: 1.1, w: rw, h: 4.2, barDir: "col", chartColors: [LIGHT, BLUE], showValue: true, dataLabelPosition: "outEnd", dataLabelFormatCode: "0.0",
    valAxisMinVal: 0, valAxisMaxVal: 115, valAxisMajorUnit: 25, showLegend: true, legendPos: "b", legendFontSize: 12, catAxisLabelFontSize: 13, dataLabelFontSize: 13,
    title: "仰向けからの成功 [%]（シミュ）" }));
  bullets(s, ["普段: 404/408 回 → 810/816 回", "1 シードあたり、実機で記録した仰向けの姿勢 17 個 × 8 回 = 136 回。シードごとには 67.6〜91.9 %",
    { t: "実機ではまだ試していない", red: true }], { x: rx, y: 5.4, w: rw, h: 1.6, fontSize: 12.5, gap: 2 });
  s.addNotes(NOTES[22]);
}

// 23 1 つの方策: 仕組み
{
  const s = slide("本編", "5. 1 つの方策 ― 仕組み");
  text(s, "これまで（11/10）", { x: M, y: 1.2, w: 2.6, h: 0.4, fontSize: 17, bold: true });
  const bw = 2.6, bh = 0.7, y1 = 1.2;
  const xs = [M + 2.7, M + 2.7 + bw + 0.5, M + 2.7 + 2 * (bw + 0.5)];
  [["起き上がりの方策", ""], ["目標角を固定", ""], ["歩行の方策", ""]].forEach(([a], i) => {
    box(s, xs[i], y1 - 0.12, bw, bh, a, null, { f1: 16 });
    if (i < 2) arrow(s, xs[i] + bw, y1 - 0.12 + bh / 2, xs[i + 1], y1 - 0.12 + bh / 2);
  });
  text(s, "2 つの方策を切り替える。歩いている途中で転んだら、人が置き直して最初から", { x: M + 2.7, y: y1 + 0.65, w: CW - 2.7, h: 0.38, fontSize: 14, color: SUB });
  text(s, "今回", { x: M, y: 2.35, w: 2.6, h: 0.4, fontSize: 17, bold: true, color: RED });
  box(s, M + 2.7, 2.23, 3 * bw + 1.0, bh, "1 つの方策: 倒れていれば起き上がり、立っていれば指令どおり歩く", null, { f1: 16, line: RED, lw: 2 });
  text(s, "押されて転んでも、そのまま起き直して歩き続ける", { x: M + 2.7, y: 3.0, w: CW - 2.7, h: 0.38, fontSize: 14, color: RED, bold: true });
  // α
  const y0 = 3.65, lw = 7.4;
  head(s, "立っている度合い α で報酬を混ぜる", M, y0, lw);
  text(s, [{ text: "報酬 ＝ いつも入る項 ＋ (1 − α) × 起き上がりの項 ＋ α × 歩行の項", options: { bold: true } }], { x: M, y: y0 + 0.5, w: lw, h: 0.42, fontSize: 16 });
  text(s, "α は胴体の向きと高さから計算（0〜1）。式と項の中身は次のページ", { x: M, y: y0 + 0.95, w: lw, h: 0.4, fontSize: 14, color: SUB });
  const ly = y0 + 2.1, lx0 = M + 1.25, lx1 = M + lw - 1.25;
  arrow(s, lx0, ly, lx1, ly, INK, false);
  [[lx0, "α = 0", "倒れている\n起き上がりの報酬だけ"], [(lx0 + lx1) / 2, "0 < α < 1", "途中\n両方を混ぜる"], [lx1, "α = 1", "四脚で立っている\n歩行の報酬だけ"]].forEach(([x, a, b]) => {
    arrow(s, x, ly - 0.12, x, ly + 0.12, INK, false);
    text(s, a, { x: x - 1.1, y: ly - 0.5, w: 2.2, h: 0.32, fontSize: 14, bold: true, align: "center" });
    text(s, b, { x: x - 1.2, y: ly + 0.18, w: 2.4, h: 0.7, fontSize: 13, align: "center" });
  });
  const rx = M + lw + 0.4, rw = W - M - rx;
  bullets(s, ["起き上がりの新しい方策から続けて学習（4000 回）", "初期状態は半分が転んだ姿勢、半分が四脚の姿勢。転んでも終わらない",
    "案を 1 つずつ変えて 3 シードずつ学習し、両方を学ぶ段階の 4 つ目の案で、先に決めた基準（歩行・起き上がり）を満たした", { t: "卒論には入れていない（興味の課題）", sub: true }],
    { x: rx, y: y0 + 0.05, w: rw, h: 3.2, fontSize: 14.5 });
  s.addNotes(NOTES[23]);
}

// 24 1 つの方策: 観測と報酬の式
{
  const s = slide("本編", "5. 1 つの方策 ― 観測（190 個）と報酬の式");
  const lw = 7.2;
  head(s, "立っている度合い α", M, 1.1, lw, { fontSize: 17 });
  text(s, [{ text: "α ＝ a_u × a_h", options: { bold: true, breakLine: true } },
    { text: "a_u ＝ clip((u − 0.90) / (0.966 − 0.90), 0, 1)　… 胸の向き u（四脚で +1）", options: { breakLine: true } },
    { text: "a_h ＝ clip((h − 0.12) / (0.175 − 0.12), 0, 1)　… 胴体の高さ h [m]", options: { breakLine: true } },
    { text: "→ 成功の判定のしきい値に届くと α = 1（clip は 0〜1 に収める）", options: { color: SUB } }],
    { x: M, y: 1.52, w: lw, h: 1.3, fontSize: 13.5 });
  const rx = M + lw + 0.3, rw = W - M - rx;
  head(s, "観測（190 個）", rx, 1.1, rw, { fontSize: 17 });
  bullets(s, ["起き上がりの 184 個（15 枚目）", "＋ 指令 3（前後・左右・旋回の速さ）", "＋ 歩くリズム 2（位相の cos・sin）", "＋ たまった向きのずれ 1"],
    { x: rx, y: 1.52, w: rw, h: 1.3, fontSize: 13.5, gap: 1 });
  text(s, [{ text: "報酬 ＝ Σ いつも入る項 ＋ (1 − α) × Σ 起き上がりの項 ＋ α × Σ 歩行の項", options: { bold: true } }],
    { x: M, y: 2.9, w: CW, h: 0.4, fontSize: 16, color: RED });
  const cy = 3.38, ch = 2.6;
  const col = (x, w, t, items, n2) => {
    rect(s, x, cy, w, ch);
    text(s, t, { x: x + 0.1, y: cy + 0.05, w: w - 0.2, h: 0.36, fontSize: 14, bold: true, color: NAVY });
    if (!n2) { text(s, items.join("\n"), { x: x + 0.12, y: cy + 0.45, w: w - 0.24, h: ch - 0.5, fontSize: 13 }); return; }
    const h2 = Math.ceil(items.length / 2);
    text(s, items.slice(0, h2).join("\n"), { x: x + 0.12, y: cy + 0.45, w: w / 2 - 0.15, h: ch - 0.5, fontSize: 13 });
    text(s, items.slice(h2).join("\n"), { x: x + w / 2, y: cy + 0.45, w: w / 2 - 0.12, h: ch - 0.5, fontSize: 13 });
  };
  const c1 = 3.55, c2 = 3.2, c3 = CW - c1 - c2 - 0.3;
  col(M, c1, "いつも入る項（α に関係なく）", ["胸の向き +1.0", "胴体の高さ（起き上がり）+2.0", "床に触れる所 −1.0", "関節の速さの上限 −0.5", "可動域の端 −5.0",
    "速さの追従 +5.0", "旋回の追従 +1.0", "指令からのずれ −10", "たまった向きのずれ −10"]);
  col(M + c1 + 0.15, c2, "(1 − α) 倍: 起き上がりの項", ["姿勢 +2.0", "成功 +3.0", "立ったあとの揺れ −2.0", "トルクの上限（60 %）−10", "行動の変化 −0.005"]);
  col(M + c1 + c2 + 0.3, c3, "α 倍: 歩行の項（v31 の残り）", ["生存 +0.5", "足上げ +1.0", "膝の曲げ +1.8", "位相どおりの接地 +0.18", "胴体の傾き −5.0", "足裏の水平 −4.5",
    "胴体の高さ（歩行）−3.0", "胴体の揺れ −0.2", "上下の速さ −0.1", "トルクの上限 −12", "行動の変化 −0.02", "行動の 2 階差分 −0.01", "関節の速さ −0.001", "トルクの 2 乗 −0.0005"], true);
  text(s, [{ text: "指令の追従は「いつも」に入れた: ", options: { bold: true, color: RED } },
    { text: "歩行の項を全部 α 倍にすると、倒れたままのほうが罰が少なく得になり、学習が崩れた（300 回で起き上がりの成功 94 % → 7 %）。倒れている間の速さは 0 として数える" }],
    { x: M, y: 6.1, w: CW, h: 0.7, fontSize: 14 });
  s.addNotes(NOTES[24]);
}

// 25 1 つの方策: シミュと実機
{
  const s = slide("本編", "5. 1 つの方策 ― シミュと実機");
  const y = srVideo(s, "SR_unified");
  bullets(s, ["同じ方策・同じ指令（5 秒止まる → 前進 0.3 m/s）。実機は手で押し、シミュは 11 秒に横から押した",
    "実機（11/25、7 回）: うつ伏せから 5 回とも 1.4〜3.6 秒で四脚。前進・旋回も指令どおり。押されて仰向けに転んでも約 4 秒で起き直した（シミュ 4.4 秒）",
    { t: "課題: 置いた仰向けからは 12〜13 秒かかった（同じ姿勢をシミュに置くと 1〜4.6 秒 → 姿勢ではなく実機との差）", red: true }],
    { x: M, y: y + 0.15, w: CW, h: 7.0 - y - 0.15, fontSize: 15, gap: 3 });
  s.addNotes(NOTES[25]);
}

// 26 まとめと課題
{
  const s = slide("本編", "6. まとめと課題");
  s.addTable([[H("テーマ"), H("できたこと"), H("課題")],
    [Bd("四脚歩行"), "胴体を倒した四脚の設計・座標の直し方・トルクを抑える報酬で、実機が計 108 秒、転倒なしで歩いた。版の比較は 3 シードと 2σ で判断", "実機の速さ・向きを、カメラとマーカーで測り直す"],
    [Bd("起き上がり"), "比例ゲインを実機の硬さに合わせて学習し、実機でうつ伏せ・仰向け・横向きから起き上がって歩行へ。剛性が低い条件の仰向けもシミュで 78.8 %（643/816 回）に", "新しい方策を実機で確かめる"],
    [Bd("1 つの方策"), "実機で、起き上がり → 歩行 → 押されて転んでも起き直す、までつながった", "置いた仰向けからが遅い原因を調べる"]],
    tableOpts({ y: 1.25, colW: [1.9, 6.9, CW - 8.8], rowH: [0.45, 1.1, 1.1, 0.85], fontSize: 16 }));
  text(s, "今後の予定", { x: M, y: 5.1, w: 4, h: 0.4, fontSize: 18, bold: true, color: NAVY });
  bullets(s, ["12/20 までに実機の実験（歩行の測り直し・新しい起き上がりの方策）を終える → 卒論の仕上げ",
    "相談: 1 つの方策を卒論に入れるか（案: 今後の課題として 1〜2 ページ）"], { x: M, y: 5.55, w: CW, h: 1.3, fontSize: 17 });
  s.addNotes(NOTES[26]);
}

// =====================================================================================================
// 付録（質疑のときだけ出す）
// =====================================================================================================
pres.addSection({ title: "付録" });
{
  const s = pres.addSlide({ masterName: "PLAIN", sectionTitle: "付録" });
  text(s, "付録", { x: M, y: 2.9, w: CW, h: 1.0, fontSize: 40, bold: true, color: NAVY, align: "center", valign: "middle" });
}

// A1 学習の仕組み
{
  const s = slide("付録", "A1 学習の仕組み");
  const bx = (x, y, w, h, t1, t2) => { rect(s, x, y, w, h); text(s, [{ text: t1, options: { bold: true, fontSize: 17, breakLine: true } }, { text: t2, options: { fontSize: 13, color: SUB } }], { x: x + 0.1, y, w: w - 0.2, h, align: "center", valign: "middle" }); };
  bx(M, 1.6, 2.7, 1.15, "方策", "ニューラルネットワーク\n観測 122 次元 → 22 関節");
  bx(M + 4.3, 1.6, 2.9, 1.15, "シミュ（Genesis）", "4096 体を同時に\n20 ms ごとに進める");
  bx(M + 4.3, 3.7, 2.9, 1.0, "報酬", "良い動きに加点、悪い動きに減点");
  bx(M, 3.7, 2.7, 1.0, "PPO", "報酬が増えるように\n方策を少し直す");
  arrow(s, M + 2.7, 1.95, M + 4.3, 1.95); text(s, "行動（目標角）", { x: M + 2.75, y: 1.6, w: 1.5, h: 0.3, fontSize: 12, color: SUB, align: "center" });
  arrow(s, M + 4.3, 2.45, M + 2.7, 2.45); text(s, "観測", { x: M + 2.75, y: 2.47, w: 1.5, h: 0.3, fontSize: 12, color: SUB, align: "center" });
  arrow(s, M + 5.75, 2.75, M + 5.75, 3.7); arrow(s, M + 4.3, 4.2, M + 2.7, 4.2); arrow(s, M + 1.35, 3.7, M + 1.35, 2.75);
  bullets(s, ["この 1 周 = 1 イテレーション（4096 体 × 24 周期）。歩行は 4000 回、GPU 1 枚で 73〜89 分",
    "体ごとに摩擦・質量・重心・関節の 0 点を変えて、実機との差に強くする（起き上がりは比例ゲインも）"], { x: M, y: 5.0, w: 7.3, h: 1.8, fontSize: 15 });
  const rx = M + 7.8, rw = CW - 7.8;
  text(s, "実機へは学習し直さずに持ち出す", { x: rx, y: 1.6, w: rw, h: 0.4, fontSize: 16, bold: true });
  ["学習した方策（PC で 20 ms ごと）", "UDP で 100 Hz（Meridim90）", "ESP32（改造したファーム）", "サーボ 22 個（目標角）"].forEach((c, i) => {
    const y = 2.15 + i * 0.95;
    rect(s, rx, y, rw, 0.58);
    text(s, c, { x: rx, y, w: rw, h: 0.58, fontSize: 14, align: "center", valign: "middle" });
    if (i < 3) arrow(s, rx + rw / 2, y + 0.58, rx + rw / 2, y + 0.95);
  });
}

// A2 シード
{
  const s = slide("付録", "A2 シードによるばらつき（完成した方策）");
  bullets(s, ["同じ設定でシードだけ変えると、完成した方策の差は小さいが、覚える時期と歩き方のくせが変わる",
    { t: "はじめてできた学習の回数（シード 1・2・3）: その場旋回 200・100・300、前進 400・600・500、押されても転ばない 2000・1600・1700、膝を大きく振る 2900・3000・3800", sub: true },
    "起き上がりの最後の比較（剛性が低い条件）は差が大きかったので 6 シードにした（右）"], { x: M, y: 1.3, w: CW, h: 2.1, fontSize: 16 });
  s.addChart(pres.charts.BAR, [{ name: "前進", labels: ["シード 1", "シード 2", "シード 3"], values: [0.235, 0.229, 0.235] }], chartBase({
    x: M, y: 2.7, w: 5.4, h: 4.1, barDir: "col", chartColors: [GRAY], showValue: true, dataLabelPosition: "outEnd", dataLabelFormatCode: "0.000",
    valAxisMinVal: 0, valAxisMaxVal: 0.3, valAxisMajorUnit: 0.1, valAxisLabelFormatCode: "0.0", showLegend: false, catAxisLabelFontSize: 12, dataLabelFontSize: 12,
    title: "歩行（v31）の前進 [m/s]" }));
  s.addChart(pres.charts.BAR, [{ name: "成功", labels: ["1", "2", "3", "4", "5", "6"], values: [67.6, 70.6, 84.6, 81.6, 76.5, 91.9] }], chartBase({
    x: M + 6.0, y: 2.7, w: CW - 6.0, h: 4.1, barDir: "col", chartColors: [BLUE], showValue: true, dataLabelPosition: "outEnd", dataLabelFormatCode: "0.0",
    valAxisMinVal: 0, valAxisMaxVal: 100, valAxisMajorUnit: 25, showLegend: false, catAxisLabelFontSize: 12, dataLabelFontSize: 12,
    title: "新しい起き上がりの方策、剛性が低い条件の仰向け [%]（シードごと 136 回）" }));
}

// A3 比例ゲインの掃引
{
  const s = slide("付録", "A3 比例ゲインを変えたときの起き上がり（今の方策）");
  s.addTable([[H("比例ゲイン"), H("仰向け（実機の姿勢 17 × 8）"), H("寝返りの時間（中央値）"), H("うつ伏せ（実機の姿勢 20 × 4）")],
    ["7（学習の中心）", "98.5〜100 %", "3.2〜3.4 s", "100 %"], ["6", "73.5〜86.0 %", "3.9〜4.0 s", "97.5〜98.8 %"],
    ["5", "2.9〜12.5 %", "5.1〜5.4 s", "12.5〜36.2 %"], ["4", "0 %", "7.1〜7.3 s", "0 %"], ["3", "0 %", "届かない", "0 %"]],
    tableOpts({ colW: [2.3, 3.4, 3.0, CW - 8.7], rowH: 0.55, fontSize: 15 }));
  bullets(s, ["シミュ、3 シードの範囲。判定の基準は結果を見る前に固定した（11/13）", "全関節を一様に 5 にした模型は、実機そのものではない",
    "ずれの上限を 0.10 rad に広げるだけでも、比例ゲイン 5 の仰向けは 7.8 → 93.9 %（出せる力が 1.25 倍。実機ではまだ 0.08 rad でしか動かしていない）"],
    { x: M, y: 5.0, w: CW, h: 1.8, fontSize: 15 });
}

// A4 1 つの方策のシミュの結果
{
  const s = slide("付録", "A4 1 つの方策のシミュの結果（3 シードの平均）");
  s.addChart(pres.charts.BAR, [{ name: "前進", labels: ["歩行だけ", "1 つの方策", "切り替え"], values: [0.114, 0.157, 0.169] }], chartBase({
    x: M, y: 1.35, w: 4.4, h: 4.3, barDir: "col", chartColors: [GRAY], showValue: true, dataLabelPosition: "outEnd", dataLabelFormatCode: "0.000",
    valAxisMinVal: 0, valAxisMaxVal: 0.2, valAxisMajorUnit: 0.05, valAxisLabelFormatCode: "0.00", showLegend: false, catAxisLabelFontSize: 12, dataLabelFontSize: 12,
    title: "前進 [m/s]（比例ゲイン 7）" }));
  const L = ["普段の\nうつ伏せ", "普段の\n仰向け", "剛性が低い\n仰向け", "剛性が低い\nうつ伏せ"];
  s.addChart(pres.charts.BAR, [{ name: "1 つの方策", labels: L, values: [100, 99.5, 44.9, 10.4] }, { name: "切り替え", labels: L, values: [100, 100, 91.4, 93.7] }],
    chartBase({ x: M + 4.6, y: 1.35, w: 7.53, h: 4.3, barDir: "col", chartColors: [BLUE, "A6A6A6"], showValue: true, dataLabelPosition: "outEnd", dataLabelFormatCode: "0.0",
      valAxisMinVal: 0, valAxisMaxVal: 110, valAxisMajorUnit: 25, showLegend: true, legendPos: "t", catAxisLabelFontSize: 12, dataLabelFontSize: 12,
      title: "起き上がりの成功 [%]" }));
  bullets(s, ["先に決めた基準（歩行 0.15 m/s 以上・転倒 0、普段の起き上がり 95 % 以上）を、両方を学ぶ段階の 4 つ目の案（改善案 C）で満たした。ただし切り替える方式のほうがまだ上",
    "「歩行だけ」は卒論の歩行（比例ゲイン 25 で学習）を 7 で動かした値"], { x: M, y: 5.8, w: CW, h: 1.2, fontSize: 14 });
}

// A5 実機とシミュの切り分け
{
  const s = slide("付録", "A5 実機の姿勢をシミュに置いた結果");
  s.addImage({ path: path.join(FIG, "fig2_real_pose_sim.png"), x: M, y: 1.3, w: 7.0, h: 7.0 * 1647 / 2148 });
  bullets(s, ["置いた仰向け: シミュ 4.6・4.1 秒、実機 13.7・14.0 秒", "押されて仰向け: シミュ 3.0〜3.9 秒、実機 3.5〜4.0 秒（ほぼ同じ）",
    "実機の 2 回は、横向きで上の腕を伸ばしたまま約 5 秒止まった（そばに電源のコード）", "候補: 電源のコード、床、サーボ、IMU。どれも確かめていない"],
    { x: M + 7.3, y: 1.4, w: CW - 7.3, h: 5.3, fontSize: 15 });
}

// A6 用語
{
  const s = slide("付録", "A6 用語");
  const rows = [["方策", "観測から 22 関節の目標角を出すニューラルネットワーク"], ["報酬", "動きの良し悪しを点にしたもの。毎周期、項 × 重み × 0.02 s を足す"],
    ["イテレーション", "4096 体を 24 周期動かし、PPO で方策を直す 1 回"], ["シード", "学習で使う乱数の始まりの値"],
    ["比例ゲイン", "シミュの PD 制御で、ずれ 1 rad あたりに出すトルク [N·m/rad]。実機のサーボの硬さは「剛性」と呼ぶ"],
    ["ずれの上限", "目標角を、今の関節角から離せる幅（起き上がりは 0.08 rad）"], ["剛性が低い条件", "全関節を比例ゲイン 5 にしたシミュ（普段は 7）。11/13 の実機の失敗に似た形になる"],
    ["u（胸の向き）", "四脚・うつ伏せで +1、横向き 0、仰向け −1"], ["α（立っている度合い）", "clip((u − 0.90) / 0.066) × clip((h − 0.12) / 0.055)。h は胴体の高さ"],
    ["2σ の判定", "版の差が、シードによるばらつき（標準偏差 σ）の 2 倍を超えたときだけ差があるとする"],
    ["カリキュラム学習", "やさしい始めの姿勢から順に練習させる（起き上がりの L0 → L3）"], ["左右反転のデータ拡張", "集めた経験を左右反転したものも学習に使う"]];
  s.addTable([[H("言葉"), H("意味")], ...rows], tableOpts({ colW: [2.9, CW - 2.9], fontSize: 13, rowH: 0.42 }));
}

// ---- 書き出し: ZIP の中のフォルダーの項目を除く（validate.py の注意。remove() は中身ごと消すので、ファイルだけを写す） ----
pres.writeFile({ fileName: OUT })
  .then(() => JSZip.loadAsync(fs.readFileSync(OUT)))
  .then(async (zip) => {
    const out = new JSZip();
    // pptxgenjs はノートを 1 つの <a:t> に入れ、改行がそのまま残る。PowerPoint で段落に分かれるように、改行ごとに <a:p> を分ける
    const splitNoteParas = (xml) => xml.replace(
      /<a:p><a:r><a:rPr lang="en-US" dirty="0"\/><a:t>([\s\S]*?)<\/a:t><\/a:r><a:endParaRPr lang="en-US" dirty="0"\/><\/a:p>/,
      (all, body) => {
        const ps = body.split(/\r?\n/).filter((l) => l.trim());
        return ps.length ? ps.map((l) => `<a:p><a:r><a:rPr lang="ja-JP" altLang="en-US" dirty="0"/><a:t>${l}</a:t></a:r></a:p>`).join("") : all;  // ノートのない付録はそのまま
      });
    for (const k of Object.keys(zip.files)) {
      if (zip.files[k].dir) continue;
      let data = await zip.files[k].async("nodebuffer");
      if (/^ppt\/notesSlides\/notesSlide\d+\.xml$/.test(k)) data = Buffer.from(splitNoteParas(data.toString("utf8")), "utf8");
      out.file(k, data, { createFolders: false });
    }
    return out.generateAsync({ type: "nodebuffer", compression: "DEFLATE" });
  })
  .then((buf) => { fs.writeFileSync(OUT, buf); console.log("→", OUT); });
