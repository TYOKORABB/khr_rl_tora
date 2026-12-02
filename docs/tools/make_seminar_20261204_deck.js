// 12/4（金）のゼミの発表のスライド（.pptx）を作る（2026-12-03。同日に 3 回作り直した）。
//
// 本人の指示（12/3、3 回目）:
//  - 目次は「1. 前回までの内容、2. 前回から今回までの成果、3. 4 脚歩行、4. 起き上がり、5. 1 つの方策、6. まとめと課題」。
//  - スライドの動画は拡大できないので大きく。右に実機、左に実機と同じ視点のシミュ（4 脚・起き上がり・1 つの方策のすべて）。
//    → docs/tools/make_seminar_20261204_simreal.py で、同じ方策・同じ始めの姿勢・同じ指令のシミュを実機と時刻をそろえて横に並べた。
//  - 解説は同じ学部の大学生が分かる程度に。PPO・強化学習の説明は要らないが、シード・カリキュラム学習など、この研究で使い始めた言葉は説明する。
//  - 改善の紹介より先に、基本的にどう動かしているか・どう工夫したか・何を変えた / 足したかをまとめる。
//  - 図と表はぱっと見て分かるように簡潔に。研究の中心は情報を増やして解説する。
//  - 見た目は前の版（白い背景・題目の見出し・箇条書き・動画、AI っぽい飾りなし）のまま。
// Web で調べた発表の作法（1 枚に 1 つのこと・最初に目次・図は大きく要点だけ文字で・最後にまとめ・ページ番号）も入れた。
// 数値の出典は卒論 v20（soturon_ban、git の外）と docs/Seminar_20261204_plan.md・docs/CodeGuide/。
// 出力: media/videos/seminar_20261204/ゼミ_20261204_進捗報告.pptx（動画を埋め込む。シミュの機体と実機の動画を含むので
//       git に入れない。どこにもアップロードしない）。動画と静止画は同じフォルダーの clips/。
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
const LIGHT = "BFBFBF";
const FONT = "Yu Gothic";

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

// =====================================================================================================
// 本編（17 枚、15 分）
// =====================================================================================================
pres.addSection({ title: "本編" });

// 1 表紙
{
  const s = pres.addSlide({ masterName: "PLAIN", sectionTitle: "本編" });
  text(s, "KHR-3HV の四脚歩行と起き上がりの学習", { x: M, y: 2.2, w: CW, h: 0.9, fontSize: 36, bold: true, color: NAVY, align: "center", valign: "middle" });
  text(s, "進捗報告", { x: M, y: 3.15, w: CW, h: 0.6, fontSize: 24, align: "center", valign: "middle" });
  text(s, "2026 年 12 月 4 日", { x: M, y: 4.6, w: CW, h: 0.45, fontSize: 20, align: "center" });
  text(s, "（所属・氏名）", { x: M, y: 5.15, w: CW, h: 0.45, fontSize: 20, align: "center" });
  s.addNotes("進捗を報告します。");
}

// 2 目次
{
  const s = slide("本編", "目次");
  const items = [["前回までの内容", "研究の目的と、前回までにできたこと"], ["前回から今回までの成果", "11/11〜12/3 にやったこと"],
    ["四脚歩行", "どう動かしているか・工夫したこと・シードと評価・シミュと実機"], ["起き上がり", "どう動かしているか・工夫したこと・実機で起きなかった原因・シミュと実機・改善"],
    ["1 つの方策", "四脚歩行と起き上がりを 1 つの方策で（仕組み・シミュと実機）"], ["まとめと課題", ""]];
  items.forEach(([a, b], i) => {
    const y = 1.35 + i * 0.88;
    text(s, `${i + 1}.  ${a}`, { x: M + 0.3, y, w: 5.0, h: 0.5, fontSize: 24, bold: true, valign: "middle" });
    if (b) text(s, b, { x: M + 5.0, y, w: CW - 5.3, h: 0.5, fontSize: 17, color: SUB, valign: "middle" });
  });
  s.addNotes("今日はこの順番で話します。3 と 4 は、まずどう動かしているか、何を工夫したかを説明してから、シミュと実機の映像を並べて見せます。");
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
  s.addNotes("まず前回までの内容です。研究の目的は、二足歩行用のロボット KHR-3HV を、腕を前脚にして四脚で歩かせることと、転んでも自分で起き上がって歩きに戻れるようにすることです。学習はシミュレーションの中だけで行い、学習した方策を実機でそのまま動かします。前回までに、四脚歩行は実機で計 108 秒、転ばずに歩きました。起き上がりは、実機の 1 回目は失敗しましたが、原因を見つけて対処し、うつ伏せ・仰向け・横向きから起き上がって、そのまま歩行へ移れるようになりました。");
}

// 4 前回から今回までの成果
{
  const s = slide("本編", "2. 前回から今回までの成果（11/11〜12/3）");
  s.addTable([[H("時期"), H("テーマ"), H("やったこと"), H("結果")],
    ["11/13〜11/20", Bd("起き上がり"), "実機で起き上がれない日があった。シミュで「サーボが弱い日」を再現し、弱い日でも起き上がれるように学習を改良",
      { text: [Rd("弱い日の仰向けの成功 7.8 % → 78.8 %"), { text: "（シミュ）" }] }],
    ["11/20〜11/25", Bd("1 つの方策"), "四脚歩行と起き上がりを 1 つの方策にまとめた（卒論には入れていない、興味の課題）",
      { text: [Rd("実機で、起き上がり → 歩行 → 押されて転んでも起き直す")] }],
    ["11/20〜", Bd("四脚歩行"), "実機の速さと向きを、カメラとマーカーで測り直す準備", "道具と手順はできた（測るのはこれから）"],
    ["12/1", Bd("卒論"), "中間提出の版（61 ページ）", "四脚歩行と、11/10 までの起き上がり"]],
    tableOpts({ colW: [1.75, 1.75, 5.15, CW - 8.65], rowH: [0.5, 1.0, 1.0, 0.75, 0.6], fontSize: 16 }));
  text(s, "今日は、3〜5 の各テーマで「どう動かしているか・何を工夫したか」を説明し、シミュと実機の映像を並べて見せる",
    { x: M, y: 5.6, w: CW, h: 0.8, fontSize: 18 });
  s.addNotes("前回から今回までの成果です。起き上がりでは、実機で起き上がれない日があったので、その状態をシミュで再現し、弱い日でも起き上がれるように学習を改良しました。シミュで弱い日の仰向けの成功が 7.8 % から 78.8 % に上がりました。次に、四脚歩行と起き上がりを 1 つの方策にまとめ、11/25 の実機で、起き上がって歩き、押されて転んでも起き直すところまでつながりました。四脚歩行は実機の測り直しの準備、卒論は 12/1 に中間提出の版を出しました。");
}

// 5 四脚歩行: どう動かしているか
{
  const s = slide("本編", "3. 四脚歩行 ― どう動かしているか");
  const bx = M, bw = 5.9, bh = 0.98, g = 0.3;
  const B = [["観測（122 個の数）", "胴体の傾き・回る速さ／指令（前後・左右・旋回の速さ）／関節 22 個の角度と速さ／直前の行動／歩くリズム（位相）／たまった向きのずれ"],
    ["方策（ニューラルネットワーク）", "122 個 → 128 → 64 → 32 → 22 個（行動）"],
    ["目標角 ＝ 四脚の基本姿勢 ＋ 0.15 rad × 行動", "22 個の関節それぞれ"],
    ["サーボ（シミュでは PD 制御）", "目標角に向けて関節を動かす → 機体が動く"]];
  B.forEach(([a, b], i) => {
    const y = 1.2 + i * (bh + g);
    box(s, bx, y, bw, bh, a, b, { f1: 17, f2: 13 });
    if (i < 3) arrow(s, bx + bw / 2, y + bh, bx + bw / 2, y + bh + g);
  });
  const yb = 1.2 + 3 * (bh + g) + bh / 2, yt = 1.2 + bh / 2, xr = bx + bw + 0.35;
  arrow(s, bx + bw, yb, xr, yb, INK, false); arrow(s, xr, yb, xr, yt, INK, false); arrow(s, xr, yt, bx + bw, yt);
  text(s, "20 ms\nごとに\nくり返す", { x: xr + 0.1, y: (yt + yb) / 2 - 0.45, w: 1.0, h: 0.9, fontSize: 13, color: SUB });
  const rx = 8.15, rw = W - M - rx;
  const iw = rw, ih = iw * 420 / 600;
  img(s, "IMG_sim_pose.png", rx, 1.2, iw, ih);
  text(s, "前 →", { x: rx + iw - 0.9, y: 1.25, w: 0.85, h: 0.35, fontSize: 16, bold: true, align: "right" });
  text(s, "後脚（足）", { x: rx + 0.1, y: 1.2 + ih - 0.42, w: 1.6, h: 0.35, fontSize: 14, bold: true });
  text(s, "前脚（腕）", { x: rx + iw - 1.7, y: 1.2 + ih - 0.42, w: 1.6, h: 0.35, fontSize: 14, bold: true, align: "right" });
  bullets(s, ["腕を前脚にし、胴体を 90° 前に倒す（前腕と足の 4 点で立つ）", "歩き方はトロット（対角の脚を同時に出す、0.5 秒で 1 周）",
    { t: "動きの見本は与えない。報酬だけで歩き方を見つける", bold: true }, "学習: 4096 体を同時にシミュし、4000 回更新（GPU 1 枚で 73〜89 分）"],
    { x: rx, y: 1.3 + ih, w: rw, h: 3.4, fontSize: 15 });
  s.addNotes("四脚歩行をどう動かしているかです。20 ms ごとに、胴体の傾きや関節の角度、指令の速さなど 122 個の数を観測として方策に入れ、方策が 22 個の行動を出します。目標角は、四脚の基本姿勢に 0.15 rad × 行動を足したもので、サーボがそこへ関節を動かします。姿勢は右の図のように、腕を前脚にして胴体を 90° 前に倒し、前腕と足の 4 点で立ちます。歩き方はトロットです。動きの見本は与えず、報酬だけで歩き方を見つけさせています。学習は 4096 体を同時にシミュして、GPU 1 枚で 1 時間 15 分から 1 時間半ほどです。");
}

// 6 四脚歩行: 四脚にするために変えたこと
{
  const s = slide("本編", "3. 四脚歩行 ― 四脚にするために変えたこと");
  s.addTable([[H(""), H("先輩の二足歩行（土台）"), H("本研究の四脚歩行")],
    [Bd("動かす関節"), "脚の 12 個", "全身の 22 個（腕も前脚として使う）"],
    [Bd("姿勢"), "立った姿勢", "胴体を 90° 前に倒した四脚の姿勢"],
    [Bd("観測"), "71 個", "122 個（関節が 22 個になった分・1 つ前の行動と関節の速さ・たまった向きのずれ）"],
    [Bd("速さの測り方"), "胴体の座標のまま", { text: [Rd("歩く向きの座標に直す（下）")] }],
    [Bd("報酬"), "二足用", "四脚用に作り直した 18 項（次のページ）"]],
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
  s.addNotes("土台は先輩の二足歩行のプログラムです。そこから、動かす関節を脚の 12 個から全身の 22 個にし、胴体を 90° 前に倒した姿勢にしました。観測は 122 個になりました。大事なのは速さの測り方です。胴体を倒すと、胴体の z 軸、二足では上を向いていた軸が前を向きます。胴体の座標のまま報酬を計算すると、前に進むことが上下に動くことと扱われて罰が入り、前に進みません。そこで、基本姿勢の傾きの分だけ回した座標、歩く向きの座標で速さを測るようにしました。観測は実機の IMU と同じにするため、胴体の座標のままです。");
}

// 7 四脚歩行: 報酬で直した問題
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
    "報酬の 27 項を 1 つずつ外して学習し直し、外しても悪くならない 9 項を外した（27 → 18 項。全項は付録 A2）"],
    { x: M, y: 5.15, w: CW, h: 1.8, fontSize: 16, gap: 4 });
  s.addNotes("報酬は、問題が起きるたびに直してきました。v1 は止まっていても報酬がほぼもらえたので前に進まず、速さの追従の重みを上げました。いちばん大事なのはトルクです。v2 から v8 は、トルクが最大に張り付いていました。届かない目標角を出し続けても罰がなかったためで、v9 からトルクの罰を足し、今は最大トルクの 60 % を超えた分を罰しています。今の v31 では、トルクの 99 % 点が最大の 58 % です。この罰を外して学習し直すと、3 シードとも最大トルクに達したので、欠かせない項です。ほかに、足をほとんど上げない問題は、足の高さの目標を床からの高さで 4 本に同じに当てていたのが原因でした。前脚は立っているだけで約 10 cm あるので、上げるほど罰になっていました。各足の接地しているときの高さからの持ち上げで測るように直しました。横にずれる問題は、たまった向きのずれを方策に観測させて直しました。");
}

// 8 四脚歩行: シードと評価のしかた
{
  const s = slide("本編", "3. 四脚歩行 ― シードと評価のしかた");
  const lw = 6.9;
  head(s, "シードとは", M, 1.2, lw);
  bullets(s, ["学習で使う乱数の始まりの値", "設定が同じでも、シードを変えると学習の結果が変わる",
    { t: "ネットワークの初期値・試す動き・体ごとの個体差の値などが変わるため", sub: true }], { x: M, y: 1.65, w: lw, h: 1.6, fontSize: 17 });
  head(s, "評価のしかた", M, 3.35, lw);
  bullets(s, ["1 つの版を 3 シードで学習し、平均とばらつき σ を出す",
    { t: "版の差が、シードによるばらつきの 2 倍（2σ）を超えたときだけ「良くなった」とする", red: true },
    "シード 1 の値と 3 シードの平均を比べると、18 版のうち 13 版で、どれかの指標が 2σ を超えてずれていた", "評価は報酬ではなく、前もって決めた指標（速さ・横ずれ・トルク・転倒）で測る"],
    { x: M, y: 3.8, w: lw, h: 3.1, fontSize: 17 });
  const rx = M + lw + 0.3, rw = W - M - rx, vh = rw * 9 / 16;
  video(s, "V3_seeds", rx, 1.35, rw, vh, null);
  text(s, "同じ設定でシードだけ違う 3 つ（学習 300 回目）。前に歩き出したのはシード 1 だけ", { x: rx, y: 1.4 + vh, w: rw, h: 0.65, fontSize: 14, color: SUB });
  text(s, "最後（4000 回目）には 3 シードとも前進 0.229〜0.235 m/s", { x: rx, y: 2.15 + vh, w: rw, h: 0.65, fontSize: 14, color: SUB });
  s.addNotes("前回質問されたシードについてです。シードは、学習で使う乱数の始まりの値です。設定が同じでも、シードを変えるとネットワークの初期値や試す動きが変わるので、学習の結果が変わります。右の動画は、同じ設定でシードだけ違う 3 つを、学習の途中で並べたものです。前に歩き出したのはシード 1 だけです。このばらつきがあるので、1 つの版を 3 シードで学習し、版の差がシードによるばらつきの 2 倍を超えたときだけ良くなったと判断しました。シード 1 の値と 3 シードの平均を比べると、18 版のうち 13 版で、どれかの指標が 2σ を超えてずれていたので、1 回の学習では判断できません。");
}

// 9 四脚歩行: シミュと実機
{
  const s = slide("本編", "3. 四脚歩行 ― シミュと実機");
  const y = srVideo(s, "SR_walk");
  bullets(s, ["同じ方策・同じ指令の列（足踏み → 前進 0.1 → 0.2 → 0.3 m/s → 足踏み）。どちらも機体の横から",
    "実機でもシミュと同じトロットで歩く。10/13 は計 108 秒、転倒なし",
    { t: "実機はシミュより遅い（前進 0.18〜0.19 m/s、シミュの約 8 割）。向きも少しずつ変わる → カメラとマーカーで測り直す準備をした", red: true }],
    { x: M, y: y + 0.15, w: CW, h: 7.0 - y - 0.15, fontSize: 16, gap: 4 });
  s.addNotes("左がシミュ、右が実機です。同じ方策に、同じ指令の列を与えています。足踏みから、前進 0.1、0.2、0.3 m/s と速くしていきます。実機でもシミュと同じトロットで歩き、10/13 は計 108 秒、転ばずに歩きました。ただ、実機はシミュより遅く、前進の速さはシミュの約 8 割でした。向きも少しずつ変わっていきます。これを正確に測るために、カメラとマーカーで測り直す準備をしました。（動画は 18 秒。再生しながら話す）");
}

// 10 起き上がり: どう動かしているか
{
  const s = slide("本編", "4. 起き上がり ― どう動かしているか");
  text(s, "転んだ姿勢（うつ伏せ・横向き・仰向け）から、四脚の姿勢に戻る。学習のしくみは四脚歩行と同じで、次の点が違う",
    { x: M, y: 1.15, w: CW, h: 0.7, fontSize: 17 });
  s.addTable([[H(""), H("四脚歩行"), H("起き上がり")],
    [Bd("始めの姿勢"), "いつも四脚の姿勢", "転んだ姿勢の一覧から選ぶ（シミュで機体をいろいろな向きに落として集めた）"],
    [Bd("転んだら"), "そこで終わり", "続ける（1 回 8 秒）"],
    [Bd("観測"), "122 個", "184 個（過去 4 回分の観測も入れる。指令はない）"],
    [Bd("目標角"), "基本姿勢 ± 0.15 rad", "可動域いっぱいまで。ただし 1 回に 0.03 rad、今の角度から 0.08 rad まで"],
    [Bd("成功"), "―", { text: [Rd("四脚の姿勢で 1 秒止まる（8 秒以内）")] }]],
    tableOpts({ y: 1.85, colW: [2.0, 2.9, CW - 4.9], rowH: [0.42, 0.62, 0.45, 0.45, 0.62, 0.45], fontSize: 15 }));
  const y0 = 5.35, bw = 3.5, bh = 0.95, gp = (CW - 3 * bw) / 2;
  text(s, "実機での流れ", { x: M, y: y0 - 0.42, w: 3, h: 0.38, fontSize: 17, bold: true, color: NAVY });
  box(s, M, y0, bw, bh, "起き上がりの方策", "転んだ姿勢から動かす", { f1: 17, f2: 13 });
  box(s, M + bw + gp, y0, bw, bh, "目標角を固定", "四脚の姿勢が 0.1 秒続いたら", { f1: 17, f2: 13 });
  box(s, M + 2 * (bw + gp), y0, bw, bh, "歩行の方策に切り替え", "そのまま歩き出す", { f1: 17, f2: 13 });
  arrow(s, M + bw, y0 + bh / 2, M + bw + gp, y0 + bh / 2); arrow(s, M + 2 * bw + gp, y0 + bh / 2, M + 2 * (bw + gp), y0 + bh / 2);
  s.addNotes("次は起き上がりです。転んだ姿勢から四脚の姿勢に戻る動きで、学習のしくみは歩行と同じです。違うのは、始めの姿勢を転んだ姿勢の一覧から選ぶこと、転んでも終わらずに 8 秒続けること、観測に過去 4 回分を入れること、目標角を可動域いっぱいまで動かせるようにしたことです。四脚の姿勢で 1 秒止まれば成功です。実機では、起き上がりの方策で四脚の姿勢になったら目標角を固定し、歩行の方策に切り替えて歩き出します。");
}

// 11 起き上がり: 工夫したこと
{
  const s = slide("本編", "4. 起き上がり ― 工夫したこと（カリキュラム学習・報酬）");
  const lw = 6.5;
  head(s, "カリキュラム学習", M, 1.15, lw);
  text(s, "やさしい姿勢から順に練習させる方法。いきなり仰向けからだと、成功する経験がほとんどなく、報酬から学べない",
    { x: M, y: 1.6, w: lw, h: 0.8, fontSize: 16 });
  const L = [["L0", "四脚の近く"], ["L1", "ほぼうつ伏せ"], ["L2", "斜めに傾いた\n姿勢まで"], ["L3", "横向き・仰向け・\n歩行中の転倒"]];
  const sw = 1.5, sg = 0.15, sh = 0.95;
  L.forEach(([a, b], i) => {
    const x = M + i * (sw + sg), y = 3.85 - i * 0.42;
    box(s, x, y, sw, sh, a, b, { f1: 16, f2: 11, line: i === 3 ? RED : LINE, lw: i === 3 ? 2 : 1 });
    if (i < 3) arrow(s, x + sw, y + sh / 2, x + sw + sg, y + sh / 2 - 0.42);
  });
  bullets(s, ["その段階の 75 % 以上が最後の 1 秒に立っていたら、次の段階へ", "前の段階も 3 割混ぜて練習する（忘れないように）"],
    { x: M, y: 4.9, w: lw, h: 1.1, fontSize: 15 });
  const rx = M + lw + 0.45, rw = W - M - rx;
  head(s, "報酬は 3 段階", rx, 1.15, rw);
  ["① 胸を下に向ける（仰向けなら寝返り）", "② 胴体を持ち上げる", "③ 四脚の姿勢で止まる"].forEach((t, i) => {
    const y = 1.7 + i * 1.0;
    rect(s, rx, y, rw, 0.62);
    text(s, t, { x: rx + 0.15, y, w: rw - 0.3, h: 0.62, fontSize: 17, valign: "middle" });
    if (i < 2) arrow(s, rx + rw / 2, y + 0.62, rx + rw / 2, y + 1.0);
  });
  text(s, "高さの点は胸が下を向いてから、姿勢の点は立ってから入る（順番どおりに覚える）", { x: rx, y: 4.7, w: rw, h: 0.8, fontSize: 15, color: RED, bold: true });
  text(s, [{ text: "ほかに: ", options: { bold: true } }, { text: "左右反転のデータ拡張。機体は左右対称なので、集めた経験を左右反転したものも学習に使う（左右の得意・不得意を防ぐ）" }],
    { x: M, y: 6.15, w: CW, h: 0.75, fontSize: 15 });
  s.addNotes("起き上がりで工夫したことです。1 つ目はカリキュラム学習です。やさしい姿勢から順に練習させる方法で、いきなり仰向けから始めると成功する経験がほとんどなく、報酬から学べません。四脚の近くの L0 から始め、その段階で 75 % 以上が立てたら次へ進み、最後の L3 では仰向けや歩行中の転倒まで練習します。前の段階も 3 割混ぜるので、前にできたことを忘れません。2 つ目は報酬で、胸を下に向ける、胴体を持ち上げる、四脚の姿勢で止まる、の 3 段階にしました。高さの点は胸が下を向いてから、姿勢の点は立ってから入るので、順番どおりに覚えます。ほかに、機体が左右対称なので、経験を左右反転したものも学習に使っています。");
}

// 12 起き上がり: 実機で起き上がれなかった原因と対処
{
  const s = slide("本編", "4. 起き上がり ― 実機で起き上がれなかった原因と対処");
  const lw = 6.2;
  bullets(s, ["1 回目（11/6）: シミュでは同じ姿勢から 64/64 成功 → 実機は 4 回とも失敗", { t: "肩が回りきらず、腕が体の下に入らない", sub: true },
    "原因を切り分けた",
    { t: "電源の電圧: 12 V を保っていた → 主な原因ではない", sub: true },
    { t: "サーボの保護機能（働くと数秒で電流が半分ほどに落ちる）: 落ちていない → 主な原因ではない", sub: true },
    { t: "サーボの中の硬さ: 電流が「目標角と今の角度のずれ」に比例 → 出せる力は「硬さ × ずれ」で決まる", sub: true },
    { t: "シミュの比例ゲイン（関節の硬さ）を 25 → 7 にすると、実機の結果を再現できた（右）", red: true }],
    { x: M, y: 1.2, w: lw, h: 4.2, fontSize: 16, gap: 4 });
  const rx = M + lw + 0.3, rw = W - M - rx;
  const L = ["0.05 rad・8 秒", "0.05 rad・16 秒", "0.08 rad・8 秒"];
  s.addChart(pres.charts.BAR, [{ name: "実機（各 4 回）", labels: L, values: [0, 50, 100] },
    { name: "シミュ: 比例ゲイン 25（学習と同じ）", labels: L, values: [100, 100, 100] },
    { name: "シミュ: 比例ゲイン 7", labels: L, values: [0, 47.5, 97.5] }], chartBase({
    x: rx, y: 1.15, w: rw, h: 4.1, barDir: "col", chartColors: ["404040", LIGHT, BLUE], showValue: true, dataLabelPosition: "outEnd", dataLabelFormatCode: "0",
    valAxisMinVal: 0, valAxisMaxVal: 115, valAxisMajorUnit: 25, showLegend: true, legendPos: "b", catAxisLabelFontSize: 13, dataLabelFontSize: 12,
    showCatAxisTitle: true, catAxisTitle: "ずれの上限・試行の時間", catAxisTitleFontSize: 12, catAxisTitleColor: SUB, catAxisTitleFontFace: FONT,
    title: "うつ伏せから四脚の姿勢になった割合 [%]" }));
  text(s, "対処", { x: M, y: 5.45, w: 2, h: 0.38, fontSize: 18, bold: true, color: NAVY });
  bullets(s, ["① ずれの上限を 0.05 → 0.08 rad に広げる（学習し直さずに、11/9 はうつ伏せから 8/8 成功）",
    "② 比例ゲインを 5〜10 の乱数にして学習し直す　③ 四脚の姿勢になったら目標角を固定（立ったあとの揺れを止める）",
    { t: "→ 11/10: 仰向け・横向きからも起き上がり、そのまま歩行へ", red: true }], { x: M, y: 5.85, w: CW, h: 1.2, fontSize: 15, gap: 2 });
  s.addNotes("起き上がりで一番時間を使ったところです。実機の 1 回目は、シミュでは 64 回すべて成功する姿勢から、4 回とも失敗しました。肩が回りきらず、腕が体の下に入りませんでした。原因を切り分けると、電源の電圧は保たれていて、サーボの保護機能で出力が下がった様子もありませんでした。一方で、止まった肩の電流は、目標角と今の角度のずれに比例していました。つまり、サーボが出せる力は硬さ×ずれで決まります。シミュの比例ゲイン、つまり関節の硬さを学習の 25 から 7 に下げると、右のグラフのように実機の結果をほぼ再現できました。そこで、ずれの上限を広げ、比例ゲインを 5〜10 の乱数にして学習し直し、立ったら目標角を固定するようにしました。11/10 には仰向けや横向きからも起き上がり、そのまま歩行に移れました。");
}

// 13 起き上がり: シミュと実機
{
  const s = slide("本編", "4. 起き上がり ― シミュと実機");
  const y = srVideo(s, "SR_getup");
  bullets(s, ["実機の記録（関節の角度と胴体の傾き）から、同じ始めの姿勢をシミュに置いた。比例ゲインは実機に合わせて 7",
    "寝返り → 胸を持ち上げる → 四脚の姿勢、の順はシミュと実機で同じ",
    { t: "四脚の姿勢になるまで: シミュ 5.0 秒、実機 4.3 秒。そのあと目標角を固定して止まる", red: true }],
    { x: M, y: y + 0.15, w: CW, h: 7.0 - y - 0.15, fontSize: 16, gap: 4 });
  s.addNotes("左がシミュ、右が 11/10 の実機です。実機の記録から関節の角度と胴体の傾きを取り、同じ始めの姿勢をシミュに置きました。比例ゲインは実機に合わせて 7 です。寝返りをして、胸を持ち上げ、四脚の姿勢になる順番は同じで、四脚の姿勢になるまでシミュは 5.0 秒、実機は 4.3 秒でした。そのあと目標角を固定して止まります。（動画は 9 秒）");
}

// 14 起き上がり: 前回からの改善
{
  const s = slide("本編", "4. 起き上がり ― 前回からの改善（サーボが弱い日）");
  const lw = 6.3;
  bullets(s, ["11/13 の実機: 仰向けから 5 回とも起き上がれなかった（11/10 は成功）",
    "シミュで比例ゲインを 7 → 5 に下げると、同じように寝返りが遅れて失敗 → 「サーボが弱い日」としてシミュで評価する",
    "学習を変えた: 硬さを関節ごとに別々の値にし、範囲を 4〜9 に下げた ＋ 長く学習",
    { t: "弱い日の仰向け 7.8 % → 78.8 %", red: true }, "普段の日は 99 % のまま。実機ではまだ試していない"],
    { x: M, y: 1.25, w: lw, h: 5.0, fontSize: 17 });
  const rx = M + lw + 0.3, rw = W - M - rx;
  const L = ["普段（比例ゲイン 7）", "弱い日（比例ゲイン 5）"];
  s.addChart(pres.charts.BAR, [{ name: "今の方策（11/10 の実機で使用）", labels: L, values: [99.0, 7.8] },
    { name: "新しい方策（次の実機の候補）", labels: L, values: [99.3, 78.8] }], chartBase({
    x: rx, y: 1.2, w: rw, h: 4.6, barDir: "col", chartColors: [LIGHT, BLUE], showValue: true, dataLabelPosition: "outEnd", dataLabelFormatCode: "0.0",
    valAxisMinVal: 0, valAxisMaxVal: 115, valAxisMajorUnit: 25, showLegend: true, legendPos: "b", catAxisLabelFontSize: 14, dataLabelFontSize: 13,
    title: "仰向けからの成功 [%]（シミュ）" }));
  text(s, "仰向け = 実機で記録した仰向けの姿勢 17 個をシミュに置く。今の方策は 3 シード、新しい方策は 6 シードの平均。案は 1 つずつ変えて 15 案を試した（付録 A6）",
    { x: M, y: 6.45, w: CW - 1.0, h: 0.4, fontSize: 13, color: SUB });
  s.addNotes("前回からの改善です。11/13 の実機では、仰向けから 5 回とも起き上がれませんでした。シミュで比例ゲインを 7 から 5 に下げると、同じように寝返りが遅れて失敗したので、これをサーボが弱い日として評価に使いました。学習では、関節の硬さを関節ごとに別々の値にし、範囲を 4〜9 に下げ、長く学習しました。その結果、弱い日の仰向けの成功が 7.8 % から 78.8 % に上がり、普段の日は 99 % のままです。実機ではまだ試していません。");
}

// 15 1 つの方策: 仕組み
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
  text(s, [{ text: "報酬 ＝ (1 − α) × 起き上がりの項 ＋ α × 歩行の項 ＋ いつも入る項", options: { bold: true } }], { x: M, y: y0 + 0.5, w: lw, h: 0.42, fontSize: 17 });
  text(s, "α は胴体の向きと高さから計算（0〜1）。いつも入る項 = 安全のための罰・指令の追従など", { x: M, y: y0 + 0.95, w: lw, h: 0.6, fontSize: 14, color: SUB });
  const ly = y0 + 2.1, lx0 = M + 1.25, lx1 = M + lw - 1.25;
  arrow(s, lx0, ly, lx1, ly, INK, false);
  [[lx0, "α = 0", "倒れている\n起き上がりの報酬だけ"], [(lx0 + lx1) / 2, "0 < α < 1", "途中\n両方を混ぜる"], [lx1, "α = 1", "四脚で立っている\n歩行の報酬だけ"]].forEach(([x, a, b]) => {
    arrow(s, x, ly - 0.12, x, ly + 0.12, INK, false);
    text(s, a, { x: x - 1.1, y: ly - 0.5, w: 2.2, h: 0.32, fontSize: 14, bold: true, align: "center" });
    text(s, b, { x: x - 1.2, y: ly + 0.18, w: 2.4, h: 0.7, fontSize: 13, align: "center" });
  });
  const rx = M + lw + 0.4, rw = W - M - rx;
  bullets(s, ["起き上がりの方策（新しい方策）から続けて学習", "観測 190 個（起き上がりの 184 個 ＋ 指令 3・リズム 2・向きのずれ 1）",
    "案を 1 つずつ変えて 3 シードずつ学習し、両方を学ぶ段階の 4 つ目の案で、先に決めた基準（歩行・起き上がり）を満たした", { t: "卒論には入れていない（興味の課題）", sub: true }],
    { x: rx, y: y0 + 0.05, w: rw, h: 3.2, fontSize: 15 });
  s.addNotes("ここからは卒論に入れていない、興味で進めている課題です。これまでは、起き上がりの方策で立ったら目標角を固定し、歩行の方策に切り替えていました。歩いている途中で転ぶと、人が置き直す必要があります。今回は 1 つの方策で、倒れていれば起き上がり、立っていれば歩くようにしました。胴体の向きと高さから、立っている度合い α を 0 から 1 で計算し、倒れているときは起き上がりの報酬、立っているときは歩行の報酬で学習します。起き上がりの新しい方策から続けて学習し、4 つ目の案で、先に決めた基準を満たしました。");
}

// 16 1 つの方策: シミュと実機
{
  const s = slide("本編", "5. 1 つの方策 ― シミュと実機");
  const y = srVideo(s, "SR_unified");
  bullets(s, ["同じ方策・同じ指令（5 秒止まる → 前進 0.3 m/s）。実機は手で押し、シミュは 11 秒に横から押した",
    "実機（11/25、7 回）: うつ伏せから 5 回とも 1.4〜3.6 秒で四脚。前進・旋回も指令どおり。押されて仰向けに転んでも約 4 秒で起き直した（シミュ 4.4 秒）",
    { t: "課題: 置いた仰向けからは 12〜13 秒かかった（同じ姿勢をシミュに置くと 1〜4.6 秒 → 姿勢ではなく実機との差）", red: true }],
    { x: M, y: y + 0.15, w: CW, h: 7.0 - y - 0.15, fontSize: 15, gap: 3 });
  s.addNotes("左がシミュ、右が 11/25 の実機です。同じ方策に、5 秒止まってから前進 0.3 m/s の指令を与えています。実機は途中で手で押して倒し、シミュは 11 秒に横から押しました。どちらも仰向けまで転んでから 4 秒ほどで起き直し、また歩き出します。実機では 7 回動かし、うつ伏せからは 5 回とも数秒で四脚になり、前進と旋回も指令どおりでした。課題は、置いた仰向けからは 12〜13 秒かかったことです。実機の姿勢をそのままシミュに置くと 1〜4.6 秒で起きるので、姿勢ではなく実機とシミュの差が原因と考えていて、調べています。（動画は 21 秒）");
}

// 17 まとめと課題
{
  const s = slide("本編", "6. まとめと課題");
  s.addTable([[H("テーマ"), H("できたこと"), H("課題")],
    [Bd("四脚歩行"), "胴体を倒した四脚の設計・座標の直し方・トルクを抑える報酬で、実機が計 108 秒、転倒なしで歩いた", "実機の速さ・向きを、カメラとマーカーで測り直す"],
    [Bd("起き上がり"), "比例ゲインを実機の硬さに合わせて学習し、実機でうつ伏せ・仰向け・横向きから起き上がって歩行へ。弱い日の仰向けもシミュで 78.8 % に", "新しい方策を実機で確かめる"],
    [Bd("1 つの方策"), "実機で、起き上がり → 歩行 → 押されて転んでも起き直す、までつながった", "置いた仰向けからが遅い原因を調べる"]],
    tableOpts({ y: 1.25, colW: [1.9, 6.9, CW - 8.8], rowH: [0.45, 1.0, 1.1, 0.85], fontSize: 16 }));
  text(s, "今後の予定", { x: M, y: 5.0, w: 4, h: 0.4, fontSize: 18, bold: true, color: NAVY });
  bullets(s, ["12/20 までに実機の実験（歩行の測り直し・新しい起き上がりの方策）を終える → 卒論の仕上げ",
    "相談: 1 つの方策を卒論に入れるか（案: 今後の課題として 1〜2 ページ）"], { x: M, y: 5.45, w: CW, h: 1.3, fontSize: 17 });
  s.addNotes("まとめです。四脚歩行は、胴体を倒した四脚の設計、座標の直し方、トルクを抑える報酬で、実機で計 108 秒転ばずに歩きました。課題は実機の速さと向きの測り直しです。起き上がりは、比例ゲインを実機の硬さに合わせて学習することで、実機でいろいろな姿勢から起き上がって歩行に移れました。弱い日もシミュで 78.8 % まで上がったので、次は実機で確かめます。1 つの方策は実機でつながりましたが、置いた仰向けからが遅いのが課題です。12/20 までに実機の実験を終えて、卒論を仕上げます。1 つの方策を卒論に入れるかどうか、ご意見をいただきたいです。");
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
    "体ごとに摩擦・質量・重心・関節の 0 点・比例ゲインを変えて、実機との差に強くする"], { x: M, y: 5.0, w: 7.3, h: 1.8, fontSize: 15 });
  const rx = M + 7.8, rw = CW - 7.8;
  text(s, "実機へは学習し直さずに持ち出す", { x: rx, y: 1.6, w: rw, h: 0.4, fontSize: 16, bold: true });
  ["学習した方策（PC で 20 ms ごと）", "UDP で 100 Hz（Meridim90）", "ESP32（改造したファーム）", "サーボ 22 個（目標角）"].forEach((c, i) => {
    const y = 2.15 + i * 0.95;
    rect(s, rx, y, rw, 0.58);
    text(s, c, { x: rx, y, w: rw, h: 0.58, fontSize: 14, align: "center", valign: "middle" });
    if (i < 3) arrow(s, rx + rw / 2, y + 0.58, rx + rw / 2, y + 0.95);
  });
}

// A2 歩行の報酬
{
  const s = slide("付録", "A2 歩行の報酬（18 項）");
  s.addTable([[H("分類"), H("項目と重み")],
    ["指令どおりに動く", "並進速度の追従 5.0、旋回の追従 1.0、生存 0.5"],
    ["歩き方を作る", "足上げ 1.0、遊脚の膝の曲げ 1.8、位相どおりの接地（トロット）0.18"],
    ["まっすぐ進み、姿勢を保つ", "速度追従誤差 −10、累積ヨー角誤差 −10、胴体の傾き −5、足裏の水平 −4.5、胴体の高さ −3、ロール・ピッチの角速度 −0.2、上下の速度 −0.1"],
    ["機体を守り、滑らかに動く", { text: [{ text: "トルク上限 −12（最大の 60 % を超えた分）", options: { bold: true, color: RED } }, { text: "、行動の変化 −0.02、行動の 2 階差分 −0.01、関節速度 −0.001、トルクの二乗和 −0.0005" }] }]],
    tableOpts({ colW: [3.0, CW - 3.0], rowH: 0.62, fontSize: 14 }));
  bullets(s, ["報酬 = Σ 重み × 項 × 0.02 s（毎周期）", "速度の追従 = exp(−(指令 − 実際)² / 0.08)、トルクの減点 = Σ max(|τ| − 0.6 τmax, 0)²",
    "重みは 31 の版で 1 つずつ変えて決めた。1 項ずつ外す総点検で、効かない 9 項を外した（27 → 18 項）",
    "評価は報酬ではなく、前もって決めた指標（速さ・横ずれ・トルクの 99 % 点・転倒）で測る"], { x: M, y: 4.9, w: CW, h: 2.3, fontSize: 15 });
}

// A3 起き上がりの報酬と成功の条件
{
  const s = slide("付録", "A3 起き上がりの報酬（10 項）と成功の条件");
  s.addTable([[H("分類"), H("項目と重み")],
    ["起き上がる", "胴体の向き 1.0、胴体の高さ 2.0（胸が下のときだけ）、姿勢 2.0（向きと高さがそろってから）、成功 3.0（止まっているときだけ）"],
    ["ずるを防ぐ", "接地 −1.0（前腕と足のほかを床に着けない）"],
    ["機体を守り、滑らかに動く", "トルク上限 −10（胸が床を向くまでは 85 %、そのあと 60 %）、可動域 −5.0、立ったあとの目標角の動き −2.0、関節速度の上限 −0.5、行動の変化 −0.005"]],
    tableOpts({ colW: [3.0, CW - 3.0], rowH: 0.62, fontSize: 14 }));
  text(s, "成功の条件（5 つが 1 秒続く、8 秒以内）", { x: M, y: 4.2, w: CW, h: 0.4, fontSize: 16, bold: true });
  bullets(s, ["胴体の向き u > 0.966（四脚の向きから 15° 以内）、全関節が四脚の姿勢から 0.3 rad 以内、胴体の高さ 0.175 m 以上",
    "手足の先のほかが床に触れていない（実機では測れないので除く）、胴体の角速度 0.5 rad/s 未満"], { x: M, y: 4.65, w: CW, h: 1.5, fontSize: 15 });
  text(s, "出典: docs/CodeGuide/05_getup.md、卒論 10 章", { x: M, y: 6.4, w: CW, h: 0.35, fontSize: 12, color: SUB });
}

// A4 シード
{
  const s = slide("付録", "A4 シードによるばらつき");
  bullets(s, ["シード: 学習で使う乱数の始まりの値。設定はそのままで、これだけ変えて学習し直す",
    { t: "変わるもの: 重みの初期値、学習中に試す行動、個体差・指令・始めの姿勢・押し、データの並べ方", sub: true },
    "差がシード間のばらつきの 2 倍（2σ）を超えたときだけ「差がある」とした",
    { t: "シード 1 の値と 3 シードの平均を比べると、18 版のうち 13 版で、どれかの指標が 2σ を超えてずれた", sub: true }], { x: M, y: 1.35, w: CW, h: 2.1, fontSize: 16 });
  s.addChart(pres.charts.BAR, [{ name: "前進", labels: ["シード 1", "シード 2", "シード 3"], values: [0.235, 0.229, 0.235] }], chartBase({
    x: M, y: 3.5, w: 5.4, h: 3.3, barDir: "col", chartColors: [GRAY], showValue: true, dataLabelPosition: "outEnd", dataLabelFormatCode: "0.000",
    valAxisMinVal: 0, valAxisMaxVal: 0.3, valAxisMajorUnit: 0.1, valAxisLabelFormatCode: "0.0", showLegend: false, catAxisLabelFontSize: 12, dataLabelFontSize: 12,
    title: "歩行の前進 [m/s]" }));
  s.addChart(pres.charts.BAR, [{ name: "成功", labels: ["1", "2", "3", "4", "5", "6"], values: [67.6, 70.6, 84.6, 81.6, 76.5, 91.9] }], chartBase({
    x: M + 6.0, y: 3.5, w: CW - 6.0, h: 3.3, barDir: "col", chartColors: [BLUE], showValue: true, dataLabelPosition: "outEnd", dataLabelFormatCode: "0",
    valAxisMinVal: 0, valAxisMaxVal: 100, valAxisMajorUnit: 25, showLegend: false, catAxisLabelFontSize: 12, dataLabelFontSize: 12,
    title: "弱い日の仰向け [%]" }));
}

// A5 比例ゲインの掃引
{
  const s = slide("付録", "A5 比例ゲインを変えたときの起き上がり（今の方策）");
  s.addTable([[H("比例ゲイン"), H("仰向け（実機の姿勢 17 × 8）"), H("寝返りの時間（中央値）"), H("うつ伏せ（実機の姿勢 20 × 4）")],
    ["7（学習の中心）", "98.5〜100 %", "3.2〜3.4 s", "100 %"], ["6", "73.5〜86.0 %", "3.9〜4.0 s", "97.5〜98.8 %"],
    ["5", "2.9〜12.5 %", "5.1〜5.4 s", "12.5〜36.2 %"], ["4", "0 %", "7.1〜7.3 s", "0 %"], ["3", "0 %", "届かない", "0 %"]],
    tableOpts({ colW: [2.3, 3.4, 3.0, CW - 8.7], rowH: 0.55, fontSize: 15 }));
  bullets(s, ["シミュ、3 シードの範囲。判定の基準は結果を見る前に固定した（11/13）", "全関節を一様に 5 にした模型は、実機そのものではない"],
    { x: M, y: 5.0, w: CW, h: 1.2, fontSize: 15 });
}

// A6 試した案
{
  const s = slide("付録", "A6 試した案（15 案のうち効いた筋）");
  const y0 = 2.2, bh = 1.3, bw = 2.35, gap = 0.42;
  const node = (x, y, w, h, name, v1, v2, red) => {
    rect(s, x, y, w, h, { line: red ? RED : LINE, lw: red ? 2 : 1 });
    text(s, [{ text: name, options: { bold: true, breakLine: true, fontSize: 14 } }, { text: "仰向け " + v1, options: { breakLine: true, fontSize: 13 } }, { text: "うつ伏せ " + v2, options: { fontSize: 13 } }],
      { x: x + 0.12, y, w: w - 0.24, h, valign: "middle" });
  };
  node(M, y0, bw, bh, "今の方策", "7.8 %", "23.3 %");
  arrow(s, M + bw, y0 + bh / 2, M + bw + gap, y0 + bh / 2);
  node(M + bw + gap, y0, bw, bh, "硬さを関節ごとに", "27.9 %", "41.9 %");
  arrow(s, M + 2 * bw + gap, y0 + bh / 2, M + 2 * bw + 2 * gap, y0 + bh / 2);
  node(M + 2 * (bw + gap), y0, bw, bh, "＋範囲を 4〜9 に", "53.9 %", "59.8 %");
  const bx2 = M + 3 * bw + 3 * gap, bw2 = CW - (3 * bw + 3 * gap);
  arrow(s, M + 3 * bw + 2 * gap, y0 + bh / 2, bx2, y0 - 0.1);
  arrow(s, M + 3 * bw + 2 * gap, y0 + bh / 2, bx2, y0 + bh + 0.2);
  node(bx2, y0 - 0.75, bw2, bh, "＋下限を 3 に", "67.9 %", "54.0 %");
  node(bx2, y0 + 0.85, bw2, bh, "＋長く学習（次の実機の候補）", "78.8 %", "67.3 %", true);
  bullets(s, ["弱い日（比例ゲイン 5）の成功、シミュ。今の方策は 3 シード、ほかは 6 シードの平均",
    "「下限を 3 に」と「長く学習」は同じ所から分かれた別の案（積み重ねではない）",
    "成功はほぼ「比例ゲイン × ずれの上限」で決まる（4 × 0.10 rad と 5 × 0.08 rad はほぼ同じ）",
    "次の候補（シード 6）: 弱い日の仰向け 91.9 %・うつ伏せ 68.8 %、普段 100 %・99.3 %"], { x: M, y: 4.6, w: CW, h: 2.3, fontSize: 15 });
}

// A7 1 つの方策のシミュの結果
{
  const s = slide("付録", "A7 1 つの方策のシミュの結果（3 シードの平均）");
  s.addChart(pres.charts.BAR, [{ name: "前進", labels: ["歩行だけ", "1 つの方策", "切り替え"], values: [0.114, 0.157, 0.169] }], chartBase({
    x: M, y: 1.35, w: 4.4, h: 4.3, barDir: "col", chartColors: [GRAY], showValue: true, dataLabelPosition: "outEnd", dataLabelFormatCode: "0.000",
    valAxisMinVal: 0, valAxisMaxVal: 0.2, valAxisMajorUnit: 0.05, valAxisLabelFormatCode: "0.00", showLegend: false, catAxisLabelFontSize: 12, dataLabelFontSize: 12,
    title: "前進 [m/s]（比例ゲイン 7）" }));
  const L = ["普段の\nうつ伏せ", "普段の\n仰向け", "弱い日の\n仰向け", "弱い日の\nうつ伏せ"];
  s.addChart(pres.charts.BAR, [{ name: "1 つの方策", labels: L, values: [100, 99.5, 44.9, 10.4] }, { name: "切り替え", labels: L, values: [100, 100, 91.4, 93.7] }],
    chartBase({ x: M + 4.6, y: 1.35, w: 7.53, h: 4.3, barDir: "col", chartColors: [BLUE, "A6A6A6"], showValue: true, dataLabelPosition: "outEnd", dataLabelFormatCode: "0.0",
      valAxisMinVal: 0, valAxisMaxVal: 110, valAxisMajorUnit: 25, showLegend: true, legendPos: "t", catAxisLabelFontSize: 12, dataLabelFontSize: 12,
      title: "起き上がりの成功 [%]" }));
  bullets(s, ["先に決めた基準（歩行 0.15 m/s 以上・転倒 0、普段の起き上がり 95 % 以上）を、両方を学ぶ段階の 4 つ目の案（改善案 C）で満たした。ただし切り替える方式のほうがまだ上",
    "「歩行だけ」は卒論の歩行（比例ゲイン 25 で学習）を 7 で動かした値"], { x: M, y: 5.8, w: CW, h: 1.2, fontSize: 14 });
}

// A8 実機とシミュの切り分け
{
  const s = slide("付録", "A8 実機の姿勢をシミュに置いた結果");
  s.addImage({ path: path.join(FIG, "fig2_real_pose_sim.png"), x: M, y: 1.3, w: 7.0, h: 7.0 * 1647 / 2148 });
  bullets(s, ["置いた仰向け: シミュ 4.6・4.1 秒、実機 13.7・14.0 秒", "押されて仰向け: シミュ 3.0〜3.9 秒、実機 3.5〜4.0 秒（ほぼ同じ）",
    "実機の 2 回は、横向きで上の腕を伸ばしたまま約 5 秒止まった（そばに電源のコード）", "候補: 電源のコード、床、サーボ、IMU。どれも確かめていない"],
    { x: M + 7.3, y: 1.4, w: CW - 7.3, h: 5.3, fontSize: 15 });
}

// A9 用語
{
  const s = slide("付録", "A9 用語");
  const rows = [["方策", "観測から 22 関節の目標角を出すニューラルネットワーク"], ["報酬", "動きの良し悪しを点にしたもの。毎周期、項 × 重み × 0.02 s を足す"],
    ["イテレーション", "4096 体を 24 周期動かし、PPO で方策を直す 1 回"], ["シード", "学習で使う乱数の始まりの値"],
    ["比例ゲイン", "シミュの PD 制御で、ずれ 1 rad あたりに出すトルク [N·m/rad]。実機のサーボの硬さは「剛性」と呼ぶ"],
    ["ずれの上限", "目標角を、今の関節角から離せる幅（起き上がりは 0.08 rad）"], ["弱い日", "全関節を比例ゲイン 5 にしたシミュ（普段は 7）"],
    ["u（胴体の向き）", "四脚・うつ伏せで +1、横向き 0、仰向け −1"], ["α（立っている度合い）", "clip((u − 0.90) / 0.066) × clip((h − 0.12) / 0.055)。h は胴体の高さ"],
    ["2σ の判定", "版の差が、シードによるばらつき（標準偏差 σ）の 2 倍を超えたときだけ差があるとする"],
    ["カリキュラム学習", "やさしい始めの姿勢から順に練習させる（起き上がりの L0 → L3）"], ["左右反転のデータ拡張", "集めた経験を左右反転したものも学習に使う"]];
  s.addTable([[H("言葉"), H("意味")], ...rows], tableOpts({ colW: [2.9, CW - 2.9], fontSize: 13, rowH: 0.42 }));
}

// ---- 書き出し: ZIP の中のフォルダーの項目を除く（validate.py の注意。remove() は中身ごと消すので、ファイルだけを写す） ----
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
