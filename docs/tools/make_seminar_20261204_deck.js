// 12/4（金）のゼミの発表のスライド（.pptx）を作る（2026-12-03〜04。5 回作り直した）。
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
// 本人の指摘（12/4、5 回目。発表練習で約 25 分かかった）:
//  - 1 つの方策について「卒論に入れない」「興味の課題」とわざわざ言わない → 消した（まとめの相談も外した）。
//  - 実験・実装の細かい日付は要らない → スライドと動画の見出しから外した（今後の予定の期限だけ残した）。
//  - 観測は付録へ（突っ込まれたら見せる）→ 付録 A2・A3。
//  - 最初にシミュと実機の映像 → 2 枚目に 1 つの方策の動画（歩く → 押されて転ぶ → 起き上がる → 歩く）を置き、各テーマも映像から始めた。
//  - 重要な所はそのまま、雑でよい所は削る → 起き上がりの「どう動かしているか」と成功の判定、1 つの方策の 2 枚をそれぞれ 1 枚にした（本編 23 枚）。
// 本人の指摘（12/4、6 回目）:
//  - 「スライド１９について、比例ゲインによる差を示す映像を作成し切り替えてほしい」→ グラフを動画 V6_kp に替えた（getup/tools/weak_day_video.py --kind kp）。
//  - 「一番最初に一つの方策の映像を持ってくるのではなく、あくまで、それぞれの報告に入る前にシミュと実写の動画を出したい」
//    → 2 枚目の動画を外し、一つの方策の章の頭（21 枚目）に戻した。各章は映像から始まる。
//  - 「文章が全体的にAIっぽい」→ 用語を卒論の用語集（soturon_ban/用語集.md）にそろえ（シミュレーション・ペナルティ・イテレーション・外乱・
//    公称姿勢・初期姿勢・目標関節角の範囲・角速度・累積ヨー角誤差など）、箇条書きを体言止めに、題目の「―」をやめ「：」に、数字と日本語の間の空白を外した。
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
const N_MAIN = 23;   // 本編の枚数（原稿の「## N.」の数と同じ）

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
// 本編（23 枚）
// =====================================================================================================
pres.addSection({ title: "本編" });

// 1 表紙
{
  const s = pres.addSlide({ masterName: "PLAIN", sectionTitle: "本編" });
  text(s, "KHR-3HVの四脚歩行と起き上がりの学習", { x: M, y: 2.2, w: CW, h: 0.9, fontSize: 36, bold: true, color: NAVY, align: "center", valign: "middle" });
  text(s, "進捗報告", { x: M, y: 3.15, w: CW, h: 0.6, fontSize: 24, align: "center", valign: "middle" });
  text(s, "2026年12月4日", { x: M, y: 4.6, w: CW, h: 0.45, fontSize: 20, align: "center" });
  text(s, "（所属・氏名）", { x: M, y: 5.15, w: CW, h: 0.45, fontSize: 20, align: "center" });
  s.addNotes(NOTES[1]);
}

// 2 目次
{
  const s = slide("本編", "目次");
  const items = [["前回までの内容", ""], ["前回から今回までの成果", ""],
    ["四脚歩行", "制御の構成、報酬設計、シードと評価方法"], ["起き上がり", "成功判定、カリキュラム学習、比例ゲイン、剛性が低い条件への対策"],
    ["一つの方策", "四脚歩行と起き上がりの統合"], ["まとめと今後の課題", ""]];
  items.forEach(([a, b], i) => {
    const y = 1.35 + i * 0.88;
    text(s, `${i + 1}.  ${a}`, { x: M + 0.3, y, w: 5.0, h: 0.5, fontSize: 24, bold: true, valign: "middle" });
    if (b) text(s, b, { x: M + 5.0, y, w: CW - 5.3, h: 0.5, fontSize: 17, color: SUB, valign: "middle" });
  });
  s.addNotes(NOTES[2]);
}

// 3 前回までの内容
{
  const s = slide("本編", "前回までの内容");
  const cw = (CW - 0.4) / 2;
  head(s, "研究の目的", M, 1.2, cw);
  bullets(s, ["二足歩行ロボットKHR-3HVの四脚歩行（腕を前脚として使い、全22関節を方策で制御）",
    "転倒からの起き上がりと、歩行への復帰", "シミュレーションで学習した方策を、再学習せずに実機へ転移（Sim2Real）"],
    { x: M, y: 1.7, w: cw, h: 2.4, fontSize: 17 });
  const rx = M + cw + 0.4;
  head(s, "前回までの結果", rx, 1.2, cw);
  bullets(s, ["四脚歩行：実機で計108秒歩行（転倒なし）", "起き上がり：実機での1回目は4回とも失敗",
    { t: "原因（サーボの剛性）を特定して対処", sub: true }, { t: "うつ伏せ・仰向け・横向きから起き上がり、歩行へ移行", sub: true }],
    { x: rx, y: 1.7, w: cw, h: 2.4, fontSize: 17 });
  const iw = 4.55, ih = iw * 544 / 960, iy = 4.15;
  img(s, "IMG_sim_walk.png", M + 0.4, iy, iw, ih);
  img(s, "IMG_real_walk.png", W - M - 0.4 - iw, iy, iw, ih);
  arrow(s, M + 0.4 + iw + 0.25, iy + ih / 2, W - M - 0.4 - iw - 0.25, iy + ih / 2);
  text(s, "再学習せずに\n実機へ転移", { x: M + 0.4 + iw + 0.2, y: iy + ih / 2 - 0.85, w: CW - 2 * iw - 1.2, h: 0.75, fontSize: 15, align: "center", valign: "bottom" });
  text(s, "シミュレーション（Genesis）で学習", { x: M + 0.4, y: iy + ih + 0.04, w: iw, h: 0.35, fontSize: 14, color: SUB, align: "center" });
  text(s, "実機（同じ方策）", { x: W - M - 0.4 - iw, y: iy + ih + 0.04, w: iw, h: 0.35, fontSize: 14, color: SUB, align: "center" });
  s.addNotes(NOTES[3]);
}

// 4 前回から今回までの成果
{
  const s = slide("本編", "前回から今回までの成果");
  s.addTable([[H("テーマ"), H("内容"), H("結果")],
    [Bd("起き上がり"), "サーボの剛性が低いと、実機で仰向けから起き上がれない場合があった。剛性が低い条件でも起き上がれるよう学習方法を改良",
      { text: [Rd("剛性が低い条件の仰向けからの成功率 7.8%→78.8%"), { text: "（シミュレーション、32/408回→643/816回）" }] }],
    [Bd("一つの方策"), "四脚歩行と起き上がりを一つの方策に統合",
      { text: [Rd("実機で起き上がり、歩行、転倒後の再起き上がりを確認")] }],
    [Bd("四脚歩行"), "実機の前進速度と進行方向をカメラとマーカーで計測する準備", "計測ツールと手順を作成（計測はこれから）"],
    [Bd("卒論"), "中間提出版（61ページ）", "四脚歩行と起き上がり"]],
    tableOpts({ colW: [1.9, 5.9, CW - 7.8], rowH: [0.5, 1.15, 0.75, 0.75, 0.55], fontSize: 16 }));
  text(s, [{ text: "剛性：", options: { bold: true } }, { text: "目標関節角からずれたときにサーボが戻そうとする力の大きさ。シミュレーションでは比例ゲインで表す（起き上がりの章で説明）" }],
    { x: M, y: 5.45, w: CW, h: 0.5, fontSize: 15, color: SUB });
  s.addNotes(NOTES[4]);
}

// 5 四脚歩行：シミュレーションと実機の比較（各テーマは映像から始める）
{
  const s = slide("本編", "四脚歩行：シミュレーションと実機の比較");
  const y = srVideo(s, "SR_walk");
  bullets(s, ["同じ方策・同じ指令（足踏み→前進0.1→0.2→0.3 m/s→足踏み）。どちらも側方から撮影",
    "実機でもシミュレーションと同じトロット歩容で歩行（計108秒、転倒なし）",
    { t: "実機の前進速度は0.18〜0.19 m/s（動画から計測、シミュレーションの約8割）。進行方向も徐々にずれる→カメラとマーカーによる計測を準備", red: true }],
    { x: M, y: y + 0.15, w: CW, h: 7.0 - y - 0.15, fontSize: 16, gap: 4 });
  s.addNotes(NOTES[5]);
}

// 6 四脚歩行：制御の構成
{
  const s = slide("本編", "四脚歩行：制御の構成");
  const bx = M, bw = 5.6, bh = 0.85, g = 0.27;
  const B = [["観測（122次元）", "胴体の傾き・角速度、指令、関節角・関節速度など（付録A2）"],
    ["方策（ニューラルネットワーク）", "122 → 128 → 64 → 32 → 22（行動）"],
    ["行動 → 目標関節角", "目標関節角 ＝ 公称姿勢 ＋ 0.15 rad × 行動（右下）"],
    ["サーボ（シミュレーションではPD制御）", "目標関節角に追従して関節を駆動"]];
  B.forEach(([a, b], i) => {
    const y = 1.2 + i * (bh + g);
    box(s, bx, y, bw, bh, a, b, { f1: 16, f2: 13, line: i === 2 ? RED : LINE, lw: i === 2 ? 2 : 1 });
    if (i < 3) arrow(s, bx + bw / 2, y + bh, bx + bw / 2, y + bh + g);
  });
  const yb = 1.2 + 3 * (bh + g) + bh / 2, yt = 1.2 + bh / 2, xr = bx + bw + 0.3;
  arrow(s, bx + bw, yb, xr, yb, INK, false); arrow(s, xr, yb, xr, yt, INK, false); arrow(s, xr, yt, bx + bw, yt);
  text(s, "20 ms\n周期", { x: xr + 0.08, y: (yt + yb) / 2 - 0.3, w: 0.8, h: 0.6, fontSize: 13, color: SUB });
  bullets(s, ["目標の歩容：トロット（周期0.5秒）", { t: "参照する動きは与えず、報酬のみで歩容を獲得", bold: true },
    "学習：4096体を並列に計算し、4000イテレーション（GPU1枚で73〜89分）"], { x: M, y: 5.6, w: 6.3, h: 1.4, fontSize: 14, gap: 3 });
  // 右上：公称姿勢
  const rx = 7.0, rw = W - M - rx, iw = 4.4, ih = iw * 420 / 600, ix = rx + (rw - iw) / 2;
  img(s, "IMG_sim_pose.png", ix, 1.15, iw, ih);
  text(s, "前 →", { x: ix + iw - 0.9, y: 1.2, w: 0.85, h: 0.35, fontSize: 15, bold: true, align: "right" });
  text(s, "後脚", { x: ix + 0.1, y: 1.15 + ih - 0.4, w: 1.6, h: 0.35, fontSize: 13, bold: true });
  text(s, "前脚（腕）", { x: ix + iw - 1.7, y: 1.15 + ih - 0.4, w: 1.6, h: 0.35, fontSize: 13, bold: true, align: "right" });
  text(s, "公称姿勢：腕を前脚とし、胴体を90°前傾", { x: rx, y: 1.2 + ih, w: rw, h: 0.35, fontSize: 13, color: SUB, align: "center" });
  // 右下：行動と目標関節角の関係
  head(s, "行動と目標関節角の関係（1関節）", rx, 4.75, rw, { fontSize: 17, color: RED });
  const nx0 = 7.9, nx1 = 11.9, ny = 5.6, nm = (nx0 + nx1) / 2;
  arrow(s, nx0 - 0.3, ny, nx1 + 0.3, ny, INK, false);
  [[nx0, "行動 −1", "公称姿勢 −0.15 rad"], [nm, "行動 0", "公称姿勢"], [nx1, "行動 +1", "公称姿勢 +0.15 rad"]].forEach(([x, a, b]) => {
    arrow(s, x, ny - 0.1, x, ny + 0.1, INK, false);
    text(s, a, { x: x - 1.0, y: ny - 0.42, w: 2.0, h: 0.3, fontSize: 13, bold: true, align: "center" });
    text(s, b, { x: x - 1.1, y: ny + 0.14, w: 2.2, h: 0.3, fontSize: 12, align: "center" });
  });
  bullets(s, ["方策は公称姿勢からの変位を出力する（行動0で公称姿勢）",
    "行動のスケールは0.15 rad（8.6°）。二足歩行の0.25 radから縮小（大きいと学習初期に転倒しやすい）"], { x: rx, y: 6.1, w: rw, h: 0.9, fontSize: 12.5, gap: 2 });
  s.addNotes(NOTES[6]);
}

// 7 四脚歩行：二足歩行からの変更点
{
  const s = slide("本編", "四脚歩行：二足歩行からの変更点");
  s.addTable([[H(""), H("二足歩行（先輩のプログラム）"), H("四脚歩行（本研究）")],
    [Bd("制御する関節"), "脚の12関節", "全身の22関節（腕を前脚として使用）"],
    [Bd("姿勢"), "直立", "胴体を90°前傾させた四脚の姿勢"],
    [Bd("観測"), "71次元", "122次元（付録A2）"],
    [Bd("速度の評価"), "胴体座標系", { text: [Rd("進行方向の座標系に変換（下図）")] }],
    [Bd("報酬"), "二足歩行用", "四脚歩行用に再設計（18項目、次ページ）"]],
    tableOpts({ colW: [2.3, 3.6, CW - 5.9], rowH: 0.45, fontSize: 16 }));
  const y0 = 4.45;
  text(s, "座標系の変換", { x: M, y: y0, w: 3.0, h: 0.4, fontSize: 18, bold: true, color: NAVY });
  const ax = M + 0.35, ay = y0 + 0.8;
  rect(s, ax + 0.25, ay + 0.1, 0.45, 1.15, { fill: "D9D9D9" });
  arrow(s, ax + 0.475, ay + 0.1, ax + 0.475, ay - 0.3); text(s, "z（上）", { x: ax + 0.55, y: ay - 0.3, w: 0.9, h: 0.3, fontSize: 13 });
  arrow(s, ax + 0.7, ay + 0.68, ax + 1.25, ay + 0.68); text(s, "x（前）", { x: ax + 0.8, y: ay + 0.75, w: 0.9, h: 0.3, fontSize: 13 });
  text(s, "二足", { x: ax, y: ay + 1.35, w: 1.0, h: 0.35, fontSize: 14, bold: true, align: "center" });
  const bx2 = ax + 2.0;
  rect(s, bx2, ay + 0.45, 1.15, 0.45, { fill: "D9D9D9" });
  arrow(s, bx2 + 1.15, ay + 0.675, bx2 + 1.7, ay + 0.675); text(s, "z（前）", { x: bx2 + 1.2, y: ay + 0.3, w: 0.9, h: 0.3, fontSize: 13 });
  arrow(s, bx2 + 0.575, ay + 0.9, bx2 + 0.575, ay + 1.35); text(s, "x（下）", { x: bx2 + 0.65, y: ay + 1.0, w: 0.9, h: 0.3, fontSize: 13 });
  text(s, "四脚（胴体を前傾）", { x: bx2 - 0.2, y: ay + 1.35, w: 2.0, h: 0.35, fontSize: 14, bold: true, align: "center" });
  bullets(s, ["胴体を前傾させると、胴体座標系のz軸（二足歩行では上方向）が前方を向く",
    { t: "胴体座標系のまま報酬を計算すると、前進が上下方向の速度としてペナルティを受け、前進しない", red: true },
    "公称姿勢の傾き分だけ回転させた座標系（進行方向の座標系）で速度を評価", { t: "観測は胴体座標系のまま（実機のIMUと合わせるため）", sub: true }],
    { x: M + 4.6, y: y0 + 0.05, w: CW - 4.6, h: 2.4, fontSize: 16 });
  s.addNotes(NOTES[7]);
}

// 8 四脚歩行：報酬関数（18項目）
{
  const s = slide("本編", "四脚歩行：報酬関数（18項目）");
  text(s, [{ text: "報酬 ＝ Σ（重み × 報酬項目）", options: { bold: true } }, { text: " を制御周期（20 ms）ごとに加算。重みが正の項目は報酬、負の項目はペナルティ" }],
    { x: M, y: 1.12, w: CW, h: 0.4, fontSize: 15 });
  const tw = (CW - 0.25) / 2, cols = [1.95, tw - 2.75, 0.8];
  const hd = [H("報酬項目"), H("内容"), H("重み")];
  const r = (a, b, c) => [a, b, C(c)];
  const g = (a, b, c) => [a, b, c].map((t, i) => ({ text: t, options: { color: "8C8C8C", align: i === 2 ? "center" : "left" } }));   // 小さいペナルティは灰色
  s.addTable([hd, [G("指令への追従", 3)],
    r("並進速度の追従", "exp(−|指令 − 速度|² / 0.08)", "+5.0"),
    r("旋回の追従", "exp(−(指令 − ヨー角速度)² / 0.08)", "+1.0"),
    r("速度追従誤差", "前後・左右・ヨーの指令との差の二乗和", "−10"),
    r("累積ヨー角誤差", "(累積ヨー角誤差)²", "−10"),
    r("生存", "転倒していない間 1", "+0.5"),
    [G("歩容の形成", 3)],
    r("足上げ", "遊脚の足上げ量が目標（前脚1.2 cm・後脚2 cm）に近いほど大きい", "+1.0"),
    r("遊脚の膝の曲げ", "遊脚の後脚の膝の屈曲量（0.25 radで1）", "+1.8"),
    r("位相どおりの接地", "トロットの位相どおりに接地している足の数", "+0.18")],
    tableOpts({ x: M, y: 1.6, w: tw, colW: cols, rowH: 0.34, fontSize: 12 }));
  s.addTable([hd, [G("姿勢の維持", 3)],
    r("胴体の傾き", "公称姿勢からの傾きの二乗", "−5.0"),
    r("足裏の水平", "後脚の足裏の傾きの二乗（接地中・着地直前）", "−4.5"),
    r("胴体の高さ", "(高さ − 0.195 m)²", "−3.0"),
    g("ロール・ピッチ角速度", "(胴体のロール・ピッチの角速度)²", "−0.2"),
    g("上下方向の速度", "(胴体の上下方向の速度)²", "−0.1"),
    [G("機体の保護と動作の滑らかさ", 3)],
    [Rd("トルク上限"), Rd("Σ max(|トルク| − 最大トルクの60%, 0)²"), { text: "−12", options: { bold: true, color: RED, align: "center" } }],
    g("行動の変化", "Σ(a_t − a_{t−1})²", "−0.02"),
    g("行動の2階差分", "Σ(a_t − 2a_{t−1} + a_{t−2})²", "−0.01"),
    g("関節速度", "Σ(関節速度)²", "−0.001"),
    g("トルクの二乗和", "Σ(トルク)²", "−0.0005")],
    tableOpts({ x: M + tw + 0.25, y: 1.6, w: tw, colW: cols, rowH: 0.34, fontSize: 12 }));
  text(s, "灰色：動作を滑らかにするための小さなペナルティ。速度と傾きは進行方向の座標系で評価。重みは1秒あたりの値（各周期で重み × 0.02を加算）",
    { x: M, y: 6.62, w: CW, h: 0.35, fontSize: 13, color: SUB });
  s.addNotes(NOTES[8]);
}

// 9 四脚歩行：報酬設計の改善過程
{
  const s = slide("本編", "四脚歩行：報酬設計の改善過程");
  s.addTable([[H("問題"), H("原因"), H("対策（版）")],
    ["前進しない（v1：0.037 m/s）", "静止していても報酬の大部分が得られ、動くとペナルティが増える", "並進速度の追従の重みを上げ、動作へのペナルティを弱めた（v3：0.283 m/s）"],
    [Rd("トルクの飽和（v2〜v8）"), "到達できない目標関節角を出力し続けても、ペナルティがない", Rd("トルク上限のペナルティを追加（v9〜。現在は最大トルクの60%超が対象）→ v31のトルクの99%点は58%")],
    ["足上げが小さい（v12まで）", "足の高さの目標6 cmを、床からの高さで4脚に一律に適用。前脚は立つだけで約10 cmあり、足を上げるとペナルティになった", "各足の接地時の高さからの足上げ量で評価（v13）"],
    ["横方向のドリフト（v23）", "ヨー角の誤差が蓄積するが、方策からは蓄積量が観測できない", "累積ヨー角誤差を観測に追加（v25）"]],
    tableOpts({ colW: [3.1, 4.75, CW - 7.85], rowH: [0.42, 0.72, 0.72, 0.95, 0.72], fontSize: 15 }));
  bullets(s, ["v1〜v31の各版で変更は1〜数か所とし、効果を確認しながら改善",
    { t: "トルク上限のペナルティを外して再学習すると、3シードとも最大トルクに到達 → 必須の項目", red: true },
    "報酬項目のアブレーション（1項目ずつ外して再学習）で、外しても悪化しない9項目を削除（27→18項目）"],
    { x: M, y: 5.15, w: CW, h: 1.8, fontSize: 16, gap: 4 });
  s.addNotes(NOTES[9]);
}

// 10 四脚歩行：乱数のシード
{
  const s = slide("本編", "四脚歩行：乱数のシード");
  const lw = 6.85;
  text(s, [{ text: "シード：", options: { bold: true, color: RED } }, { text: "学習で使う乱数の初期値（整数）。シードを変えると、学習中に生成される乱数がすべて変わる" }],
    { x: M, y: 1.15, w: lw, h: 0.7, fontSize: 16 });
  s.addTable([[H("シードで変わるもの"), H("v31での内容")],
    [Bd("ネットワークの重みの初期値"), "学習開始時の方策"],
    [Bd("探索"), "方策の出力に正規分布の乱数を加えて行動を選択"],
    [Bd("ドメインランダム化"), "摩擦0.1〜1.5倍、胴体質量−0.1〜+0.5 kg、重心のオフセット±2 cm、関節の原点オフセット±0.02 rad"],
    [Bd("指令"), "前後±0.3 m/s・左右±0.15 m/s・旋回±0.5 rad/sから4秒ごとに選択"],
    [Bd("外乱"), "3秒ごとに向きと強さ（最大1.0 m/s）を選択"],
    [Bd("その他"), "観測ノイズ、ミニバッチの分割順"]],
    tableOpts({ x: M, y: 1.95, w: lw, colW: [2.85, lw - 2.85], rowH: 0.52, fontSize: 13.5 }));
  text(s, "→ 設定が同じでも、シードが異なれば学習結果は異なる（次ページの動画）", { x: M, y: 6.0, w: lw, h: 0.7, fontSize: 15, bold: true });
  const rx = M + lw + 0.35, rw = W - M - rx;
  head(s, "シードの設定箇所", rx, 1.15, rw);
  text(s, "① 学習の実行時にコマンドで指定", { x: rx, y: 1.62, w: rw, h: 0.32, fontSize: 13.5 });
  code(s, "python quad/khr_train_quad31.py \\\n    -e khr-quadruped31-s2 --seed 2", rx, 1.97, rw, 0.62);
  arrow(s, rx + rw / 2, 2.62, rx + rw / 2, 2.86);
  text(s, "② khr_train_quad31.py（564行目）でGenesisに渡す", { x: rx, y: 2.9, w: rw, h: 0.32, fontSize: 13.5 });
  code(s, "gs.init(backend=gs.gpu, ...,\n        seed=args.seed)", rx, 3.25, rw, 0.62);
  arrow(s, rx + rw / 2, 3.9, rx + rw / 2, 4.14);
  text(s, "③ Genesisが各ライブラリのシードを設定", { x: rx, y: 4.18, w: rw, h: 0.32, fontSize: 13.5 });
  code(s, "random.seed(seed)\nnp.random.seed(seed)\ntorch.manual_seed(seed)\ntorch.cuda.manual_seed_all(seed)", rx, 4.53, rw, 1.05);
  text(s, "左表の乱数はすべてこのシードから生成される。v31はシード1・2・3で学習し、実機ではシード2を使用",
    { x: rx, y: 5.7, w: rw, h: 0.9, fontSize: 13, color: SUB });
  s.addNotes(NOTES[10]);
}

// 11 四脚歩行：シードによる学習過程の違い
{
  const s = slide("本編", "四脚歩行：シードによる学習過程の違い");
  text(s, "シードのみが異なる3試行（左からシード1・2・3）を学習の途中と完了後で比較（同じ指令・同じ外乱、シミュレーション29秒）",
    { x: M, y: 1.08, w: CW, h: 0.35, fontSize: 14, color: SUB });
  const vw = 10.6, vh = vw * 880 / 1920, vx = (W - vw) / 2;
  video(s, "V3b_seeds", vx, 1.45, vw, vh, null);
  const ly = 1.45 + vh + 0.06, hw = CW / 2;
  [["① 100イテレーション目・左旋回：旋回できたのはシード2のみ", "② 300イテレーション目・前進：前進できたのはシード1のみ"],
    ["③ 400イテレーション目・外乱：シード1の転倒が多い（3回の測定で計37・7・16回）", "④ 学習完了：前進速度はほぼ同じ、後脚の幅は8.0・4.4・6.7 cm"]].forEach((row, i) => {
    row.forEach((t, j) => text(s, t, { x: M + j * hw, y: ly + i * 0.27, w: hw - 0.1, h: 0.27, fontSize: 13 }));
  });
  s.addNotes(NOTES[11]);
}

// 12 四脚歩行：評価方法
{
  const s = slide("本編", "四脚歩行：評価方法");
  text(s, [{ text: "評価条件：", options: { bold: true } }, { text: "128体に前進0.3 m/sを指令して12秒実行し、最初の2秒を除く10秒を測定。乱数を変えて3回。ドメインランダム化は関節の原点オフセットのみ、観測ノイズなし（版の間で条件を統一）" }],
    { x: M, y: 1.1, w: CW, h: 0.7, fontSize: 14 });
  const lw = 7.45;
  s.addTable([[H("指標"), H("定義"), H("選んだ理由")],
    [Bd("前進速度"), "進行距離 ÷ 10秒（進行方向は測定開始から1秒の移動方向）", "指令どおりの速度で進めるか"],
    [Bd("横方向ドリフト率"), "横方向の変位 ÷ 進行距離 × 100%", "実機で進行方向がずれる問題があったため"],
    [Bd("トルクの99%点"), "|トルク| ÷ 最大トルクの、全関節・全時刻での99パーセンタイル", "トルクの飽和の確認（最大値は瞬間的な値でばらつくため99%点）"],
    [Bd("転倒"), "転倒した体数", "0でなければ他の指標は採用しない"]],
    tableOpts({ x: M, y: 1.9, w: lw, colW: [1.75, 2.95, lw - 4.7], rowH: [0.4, 0.62, 0.62, 0.75, 0.5], fontSize: 13 }));
  text(s, [{ text: "報酬の合計は比較に使わない：", options: { bold: true, color: RED } }, { text: "版ごとに報酬項目と重みが異なるため。また、報酬ハッキングにより報酬だけが高くなる場合がある" }],
    { x: M, y: 5.05, w: lw, h: 0.75, fontSize: 14 });
  text(s, "各版は3シードで学習し、3シードの平均値をその版の値とする", { x: M, y: 5.9, w: lw, h: 0.4, fontSize: 14 });
  const rx = M + lw + 0.35, rw = W - M - rx;
  head(s, "2σの判定", rx, 1.9, rw);
  const ly = 2.95, l0 = rx + 0.1, l1 = rx + rw - 0.1, c0 = rx + rw * 0.42, half = rw * 0.24;
  s.addShape(pres.shapes.RECTANGLE, { x: c0 - half, y: ly - 0.16, w: 2 * half, h: 0.32, fill: { color: PALE }, line: { color: PALE } });
  arrow(s, l0, ly, l1, ly, INK, false);
  arrow(s, c0, ly - 0.16, c0, ly + 0.16, INK, false);
  text(s, "±2σ（シード間のばらつき）", { x: c0 - 1.4, y: ly - 0.5, w: 2.8, h: 0.3, fontSize: 12, align: "center", color: BLUE, bold: true });
  text(s, "比較対象の平均", { x: c0 - 1.0, y: ly + 0.2, w: 2.0, h: 0.3, fontSize: 12, align: "center" });
  dot(s, l1 - 0.35, ly, 0.08, RED);
  text(s, "新しい版\n→ 差あり", { x: l1 - 1.15, y: ly + 0.15, w: 1.3, h: 0.5, fontSize: 12, align: "right", color: RED, bold: true });
  bullets(s, ["σ：同じ設定でシードのみ変えたときの指標の標準偏差（v23、4シード）",
    "差が2σを超えた場合のみ改善・悪化と判定し、超えない場合は区別できないとする",
    "2σの値：前進速度0.010 m/s、横方向ドリフト率4.4 pt、トルクの99%点1.7 pt",
    "シード間のばらつきだけで2σを超える確率は約5%（正規分布を仮定）",
    { t: "シード1の値と3シードの平均を比べると、18版中13版でいずれかの指標が2σ以上ずれた → 1シードでは判断しない", red: true }],
    { x: rx, y: 3.6, w: rw, h: 3.4, fontSize: 13, gap: 3 });
  s.addNotes(NOTES[12]);
}

// 13 起き上がり：シミュレーションと実機の比較
{
  const s = slide("本編", "起き上がり：シミュレーションと実機の比較");
  const y = srVideo(s, "SR_getup");
  bullets(s, ["実機で記録した仰向けの初期姿勢（関節角と胴体の傾き）をシミュレーションで再現し、同じ方策を実行",
    "寝返り→胴体の持ち上げ→四脚の姿勢、の順序はシミュレーションと実機で同じ",
    { t: "四脚の姿勢に到達するまで：シミュレーション5.0秒、実機4.3秒。到達後は目標関節角を固定", red: true }],
    { x: M, y: y + 0.15, w: CW, h: 7.0 - y - 0.15, fontSize: 16, gap: 4 });
  s.addNotes(NOTES[13]);
}

// 14 起き上がり：学習の設定と成功判定
{
  const s = slide("本編", "起き上がり：学習の設定と成功判定");
  text(s, "転倒した姿勢から四脚の姿勢に戻る動作を学習。学習の仕組みは四脚歩行と同じで、主な違いは左表のとおり",
    { x: M, y: 1.1, w: CW, h: 0.4, fontSize: 16 });
  const lw = 5.6;
  head(s, "四脚歩行との違い", M, 1.6, lw, { fontSize: 17 });
  s.addTable([[H(""), H("起き上がり")],
    [Bd("初期状態"), "転倒姿勢の集合から選択（機体を様々な向きで床に落として作成した2万個）"],
    [Bd("終了条件"), "転倒しても終了しない（1エピソード8秒）"],
    [Bd("目標関節角"), "1周期の変化は0.03 radまで。現在の関節角から±0.08 radの範囲に制限"],
    [Bd("比例ゲイン"), "5〜10の一様乱数（後述）"],
    [Bd("観測"), "184次元（指令はなく、過去4周期分を含む。付録A3）"]],
    tableOpts({ x: M, y: 2.05, w: lw, colW: [1.55, lw - 1.55], rowH: [0.38, 0.75, 0.45, 0.75, 0.6, 0.6], fontSize: 13.5 }));
  text(s, "実機では、四脚の姿勢が0.1秒続いた時点で目標関節角を固定し、歩行の方策に切り替える",
    { x: M, y: 5.75, w: lw, h: 0.7, fontSize: 14, color: SUB });
  const rx = M + lw + 0.35, rw = W - M - rx;
  head(s, "成功の判定（5条件が1秒継続、8秒以内）", rx, 1.6, rw, { fontSize: 17, color: RED });
  s.addTable([[H("条件"), H("しきい値"), H("実機での計測")],
    [Bd("胸の向き u"), "u > 0.966（四脚の姿勢から15°以内）", "IMUの重力方向"],
    [Bd("関節角"), "全22関節が公称姿勢から0.3 rad（17°）以内", "サーボの関節角"],
    [Bd("胴体の高さ"), "0.175 m以上", "関節角と重力方向から推定"],
    [Bd("接地部位"), "手足の先端のみ", "計測できないため不使用"],
    [Bd("胴体の角速度"), "0.5 rad/s未満", "IMU（ジャイロ）"]],
    tableOpts({ x: rx, y: 2.05, w: rw, colW: [1.6, 2.75, rw - 4.35], rowH: [0.38, 0.5, 0.5, 0.5, 0.45, 0.45], fontSize: 12.5 }));
  const uy = 5.75, u0 = rx + 0.45, u1 = rx + rw - 0.45, ux = (u) => u0 + (u + 1) / 2 * (u1 - u0);
  text(s, "u：胴体座標系での重力方向の成分（胸が真下で+1）", { x: rx, y: 5.1, w: rw, h: 0.3, fontSize: 13, bold: true });
  arrow(s, u0, uy, u1, uy, INK, false);
  [[-1, "−1", "仰向け"], [0, "0", "横向き"], [1, "+1", "うつ伏せ・四脚"]].forEach(([u, a, b]) => {
    arrow(s, ux(u), uy - 0.1, ux(u), uy + 0.1, INK, false);
    text(s, a, { x: ux(u) - 0.5, y: uy + 0.13, w: 1.0, h: 0.26, fontSize: 12, align: "center" });
    text(s, b, { x: ux(u) - 0.9, y: uy + 0.38, w: 1.8, h: 0.28, fontSize: 12, bold: true, align: "center" });
  });
  s.addShape(pres.shapes.RECTANGLE, { x: ux(0.966), y: uy - 0.12, w: ux(1) - ux(0.966), h: 0.24, fill: { color: RED }, line: { color: RED } });
  text(s, "成功：u > 0.966", { x: ux(1) - 2.2, y: uy - 0.42, w: 2.2, h: 0.28, fontSize: 12, color: RED, bold: true, align: "right" });
  s.addNotes(NOTES[14]);
}

// 15 起き上がり：カリキュラム学習と左右対称のデータ拡張
{
  const s = slide("本編", "起き上がり：カリキュラム学習と左右対称のデータ拡張");
  const lw = 6.25;
  head(s, "カリキュラム学習", M, 1.12, lw);
  text(s, "易しい初期状態から段階的に難しくする学習方法。最初から仰向けで学習すると成功の経験がほとんど得られず、学習が進まない",
    { x: M, y: 1.55, w: lw, h: 0.75, fontSize: 15 });
  const L = [["L0", "四脚の姿勢の近傍"], ["L1", "ほぼうつ伏せ\n（u ≥ 0.9）"], ["L2", "斜めまで\n（u ≥ 0.5）"], ["L3", "横向き・仰向け\n歩行中の転倒"]];
  const sw = 1.45, sg = 0.15, sh = 0.95;
  L.forEach(([a, b], i) => {
    const x = M + i * (sw + sg), y = 3.75 - i * 0.42;
    box(s, x, y, sw, sh, a, b, { f1: 16, f2: 11, line: i === 3 ? RED : LINE, lw: i === 3 ? 2 : 1 });
    if (i < 3) arrow(s, x + sw, y + sh / 2, x + sw + sg, y + sh / 2 - 0.42);
  });
  bullets(s, ["次の段階への移行条件：直近2000エピソードで、最後の1秒に立っていた割合が75%以上",
    "出題の比率：現在の段階70%、L0 15%、合格済みの段階15%（習得した動作を忘れないため）",
    "初期状態の集合：機体を様々な向き・関節角で床に落とし、2.5秒静止させた2万個（学習に8割、評価に2割）"],
    { x: M, y: 4.85, w: lw, h: 2.15, fontSize: 13.5, gap: 3 });
  const rx = M + lw + 0.4, rw = W - M - rx;
  head(s, "左右対称のデータ拡張", rx, 1.12, rw);
  const bw2 = 2.35;
  box(s, rx, 1.65, bw2, 0.85, "収集した経験", "（観測・行動）", { f1: 15, f2: 12 });
  box(s, rx + rw - bw2, 1.65, bw2, 0.85, "左右反転した経験", "（観測・行動）", { f1: 15, f2: 12 });
  arrow(s, rx + bw2, 2.075, rx + rw - bw2, 2.075);
  text(s, "左右反転", { x: rx + bw2, y: 1.72, w: rw - 2 * bw2, h: 0.3, fontSize: 12, align: "center", color: SUB });
  box(s, rx, 2.85, rw, 0.5, "元の経験と合わせ、2倍のデータで方策を更新", null, { f1: 14, line: RED, lw: 2 });
  arrow(s, rx + bw2 / 2, 2.5, rx + bw2 / 2, 2.85); arrow(s, rx + rw - bw2 / 2, 2.5, rx + rw - bw2 / 2, 2.85);
  bullets(s, ["機体は左右対称のため、反転した動作も有効な動作として学習に使える",
    "反転の方法：左右の関節を入れ替え（左肩 ↔ 右肩）、ロール・ヨー関節は符号を反転、ピッチ関節はそのまま。重力方向と角速度も反転",
    "目的：以前の版で、左側が下の横倒しから起き上がれないなどの左右差が生じたため",
    "実機での実行時は追加の処理なし"], { x: rx, y: 3.55, w: rw, h: 3.45, fontSize: 13.5, gap: 4 });
  s.addNotes(NOTES[15]);
}

// 16 起き上がり：報酬関数（10項目）
{
  const s = slide("本編", "起き上がり：報酬関数（10項目）");
  const lw = 5.0;
  const us = [], up = [], gh = [], gp = [];
  const sig = (x) => 1 / (1 + Math.exp(-x));
  for (let i = 0; i <= 40; i++) {
    const u = -1 + i * 0.05;
    us.push(u.toFixed(1).replace("-", "−"));
    up.push(((u + 1) / 2) ** 2); gh.push(sig((u - 0.7) / 0.05)); gp.push(sig((u - 0.9) / 0.03));
  }
  s.addChart(pres.charts.LINE, [{ name: "① 胸の向きの報酬", labels: us, values: up }, { name: "② 高さの報酬の係数", labels: us, values: gh },
    { name: "③ 姿勢の報酬の係数", labels: us, values: gp }], chartBase({
    x: M, y: 1.15, w: lw, h: 3.75, chartColors: [BLUE, ORANGE, "404040"], lineSize: 2, lineDataSymbol: "none",
    valAxisMinVal: 0, valAxisMaxVal: 1, valAxisMajorUnit: 0.25, catAxisLabelFrequency: 10, catAxisLabelFontSize: 12,
    showLegend: true, legendPos: "b", legendFontSize: 12,
    showCatAxisTitle: true, catAxisTitle: "胸の向き u（仰向け−1・横向き0・四脚+1）", catAxisTitleFontSize: 12, catAxisTitleColor: SUB, catAxisTitleFontFace: FONT,
    title: "胸の向きと各報酬の大きさ", titleFontSize: 14 }));
  bullets(s, ["uが大きくなるにつれて、得られる報酬項目が順に増える",
    { t: "→ 寝返り、胴体の持ち上げ、姿勢を整えて静止、の順に学習", red: true },
    "仰向けのまま腰を上げても、高さの報酬は得られない"], { x: M, y: 5.05, w: lw, h: 1.9, fontSize: 13.5, gap: 3 });
  const rx = M + lw + 0.3, rw = W - M - rx, cols = [1.7, rw - 2.4, 0.7];
  const r = (a, b, c) => [a, b, C(c)];
  s.addTable([[H("報酬項目"), H("内容"), H("重み")],
    [G("① 胸を下に向ける", 3)],
    r("胸の向き", "((u + 1) / 2)²：仰向け0、横向き0.25、四脚1", "+1.0"),
    [G("② 胴体を持ち上げる", 3)],
    r("高さ", "胴体と胸の高さ（うつ伏せ0 → 四脚の姿勢1）。u > 0.7のときのみ", "+2.0"),
    [G("③ 四脚の姿勢で静止する", 3)],
    r("姿勢", "関節角が公称姿勢に近いほど大きい（exp(−偏差²の平均 / 0.25²)）。u > 0.9かつ胴体の高さ0.15 m以上のときのみ", "+2.0"),
    r("成功", "成功条件を満たし、静止しているほど大きい", "+3.0"),
    [G("不適切な動作の抑制と機体の保護", 3)],
    r("接地部位", "胴体が上がった後、手足の先端以外で接地している部位の数", "−1.0"),
    [Rd("トルク上限"), Rd("Σ max(|トルク| ÷ 最大トルク − 0.6, 0)²（胸が下を向くまでは0.85）"), { text: "−10", options: { bold: true, color: RED, align: "center" } }],
    r("可動域の端", "可動域の端から0.03 rad以内にある関節の数", "−5.0"),
    r("関節速度の上限", "Σ max(|関節速度| − 6 rad/s, 0)", "−0.5"),
    r("起立後の揺れ", "立っている間の目標関節角の変化の二乗", "−2.0"),
    r("行動の変化", "Σ(a_t − a_{t−1})²", "−0.005")],
    tableOpts({ x: rx, y: 1.15, w: rw, colW: cols, rowH: 0.33, fontSize: 12 }));
  s.addNotes(NOTES[16]);
}

// 17 起き上がり：比例ゲインと目標関節角の範囲
{
  const s = slide("本編", "起き上がり：比例ゲインと目標関節角の範囲");
  const lw = 6.25;
  head(s, "比例ゲイン（PD制御）", M, 1.12, lw);
  rect(s, M, 1.58, lw, 0.72, { line: RED, lw: 2 });
  text(s, "トルク ＝ Kp ×（目標関節角 − 関節角）− Kd × 関節速度", { x: M + 0.12, y: 1.58, w: lw - 0.24, h: 0.72, fontSize: 14.5, bold: true, valign: "middle" });
  bullets(s, ["Kp：比例ゲイン［N·m/rad］。目標関節角からの偏差に比例した復元トルクを発生（ばね定数に相当）",
    "Kpが大きい：小さな偏差でも大きなトルク。自重や床からの反力があっても目標関節角に到達",
    "Kpが小さい：トルクが不足し、目標関節角に到達しにくい",
    "歩行の学習はKp＝25、起き上がりは5〜10の乱数。実機のサーボの剛性はKp≈7に相当（次ページ）"],
    { x: M, y: 2.42, w: lw, h: 2.2, fontSize: 13.5, gap: 3 });
  text(s, "Kpのみ変えたときの起き上がり（現在の方策、シミュレーション、仰向け136回×3シード）", { x: M, y: 4.68, w: lw, h: 0.32, fontSize: 12, bold: true });
  s.addTable([[H("Kp"), H("仰向けからの成功率"), H("寝返りの時間（中央値）")],
    [C("7（学習範囲の中心）"), C("98.5〜100%"), C("3.2〜3.4秒")], [C("6"), C("73.5〜86.0%"), C("3.9〜4.0秒")],
    [C("5"), { text: "2.9〜12.5%", options: { bold: true, color: RED, align: "center" } }, C("5.1〜5.4秒")], [C("4"), C("0%"), C("7.1〜7.3秒")]],
    tableOpts({ x: M, y: 5.02, w: lw, colW: [1.9, 2.0, lw - 3.9], rowH: 0.34, fontSize: 13 }));
  const rx = M + lw + 0.4, rw = W - M - rx;
  head(s, "目標関節角の範囲（起き上がりのみ）", rx, 1.12, rw);
  bullets(s, ["目標関節角を「現在の関節角 ± 範囲」に制限",
    "目的：床に押さえられて動けない関節で目標関節角だけが離れ、トルクが飽和するのを防ぐ",
    { t: "その代わり、発生できるトルクはおよそ「Kp × 範囲」が上限", red: true },
    "当初は±0.05 rad（学習時と同じ）。対処として±0.08 radに拡大（次ページ）"], { x: rx, y: 1.6, w: rw, h: 2.5, fontSize: 13.5, gap: 4 });
  text(s, "発生できるトルクの目安 ＝ Kp × 範囲［N·m］", { x: rx, y: 4.2, w: rw, h: 0.32, fontSize: 12.5, bold: true });
  s.addTable([[H("Kp"), H("±0.05 rad"), H("±0.08 rad")],
    [C("25（歩行の学習）"), C("1.25"), C("2.0")],
    [C("7（実機に相当）"), { text: "0.35", options: { bold: true, color: RED, align: "center" } }, { text: "0.56", options: { bold: true, color: BLUE, align: "center" } }],
    [C("5（剛性が低い条件）"), C("0.25"), C("0.40")]],
    tableOpts({ x: rx, y: 4.55, w: rw, colW: [2.3, (rw - 2.3) / 2, (rw - 2.3) / 2], rowH: 0.36, fontSize: 13 }));
  bullets(s, ["実機は0.35では起き上がれず、0.56では起き上がれた（次ページ）", "積が同じなら成功率もほぼ同じ（4 × 0.10と5 × 0.08）"],
    { x: rx, y: 6.1, w: rw, h: 0.9, fontSize: 13, gap: 2 });
  s.addNotes(NOTES[17]);
}

// 18 起き上がり：実機で失敗した原因と対処（12/4 本人の指示で、グラフを比例ゲインの比較動画 V6 に替えた）
{
  const s = slide("本編", "起き上がり：実機で失敗した原因と対処");
  const lw = 6.3;
  bullets(s, ["実機での1回目：シミュレーションでは同じ初期姿勢から64/64回成功したが、実機では4回とも失敗（肩が回りきらない）",
    "電源電圧は12 Vを維持、サーボの保護機能も作動せず → いずれも主な要因ではない",
    "停止した肩の電流が目標関節角との偏差に比例 → 発生トルクは「剛性 × 偏差」で決まる"],
    { x: M, y: 1.1, w: lw, h: 1.65, fontSize: 13.5, gap: 3 });
  const rx = M + lw + 0.3, rw = W - M - rx;
  bullets(s, [{ t: "シミュレーションのKpを25→7に下げると、実機と同じ失敗を再現（下の動画の中央）", red: true },
    "実機（うつ伏せ）：範囲±0.05 radで0/8回、±0.08 radで8/8回"],
    { x: rx, y: 1.1, w: rw, h: 1.65, fontSize: 13.5, gap: 3 });
  const vh = CW * 504 / 1920;
  video(s, "V6_kp", M, 2.8, CW, vh, null);
  text(s, [{ text: "対処：", options: { bold: true, color: NAVY } },
    { text: "① 目標関節角の範囲を±0.08 radに拡大（再学習なし）　② Kpを5〜10の乱数にして再学習　③ 四脚の姿勢で目標関節角を固定", options: { breakLine: true } },
    { text: "→ 仰向け・横向きからも起き上がり、歩行へ移行", options: { bold: true, color: RED } }],
    { x: M, y: 2.8 + vh + 0.1, w: CW, h: 0.75, fontSize: 14 });
  s.addNotes(NOTES[18]);
}

// 19 起き上がり：剛性が低い条件での失敗
{
  const s = slide("本編", "起き上がり：剛性が低い条件での失敗");
  bullets(s, ["別の日の実機実験で、仰向けから5回とも起き上がれなかった（それまでは成功）。寝返りに5〜7秒かかるか、寝返りできなかった",
    "シミュレーションでKpを7→5に下げると同様に失敗（寝返りが遅れ、8秒以内に成功条件を満たさない）",
    { t: "→ Kp＝5を「剛性が低い条件」とし、この条件でも起き上がれるよう学習方法を改良（実機の原因が剛性かは未検証）", red: true }],
    { x: M, y: 1.12, w: CW, h: 1.65, fontSize: 15, gap: 4 });
  const vh = CW * 504 / 1920;
  video(s, "V5_weak_day", M, 2.6, CW, vh, null);
  text(s, "シミュレーション。同じ仰向けの初期姿勢で各8回実行した成功回数：左8/8、中0/8、右7/8（右は次ページの改良した方策）",
    { x: M, y: 2.6 + vh + 0.08, w: CW, h: 0.4, fontSize: 15, color: SUB });
  s.addNotes(NOTES[19]);
}

// 20 起き上がり：剛性が低い条件への対策と結果
{
  const s = slide("本編", "起き上がり：剛性が低い条件への対策と結果");
  const lw = 7.0;
  head(s, "学習方法の変更（1つずつ追加して検証）", M, 1.1, lw, { fontSize: 17 });
  const St = [["現在の方策（実機で使用中）", "Kpは5〜10の乱数（全関節で同じ値）、計6000イテレーション", "7.8%", "32/408回"],
    ["① Kpを関節ごとに独立に設定", "実機のサーボは個体ごとに剛性が異なるため", "27.9%", "228/816回"],
    ["② ＋ Kpの範囲を4〜9に変更", "現在の方策は範囲の下限（5）付近で急に失敗していたため。①②は現在の方策から1500イテレーション追加", "53.9%", "440/816回"],
    ["③ ＋ 学習の延長（同じ設定で1500イテレーション追加）", "②の時点で成功率が上昇途中だったため。計9000イテレーション → 改良した方策", "78.8%", "643/816回"]];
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
  text(s, "比較：現在の方策を設定を変えずに1500イテレーション延長した場合は17.2%（70/408回）→ 学習の延長だけによる効果ではない",
    { x: M, y: sy + 4 * sh + 3 * sgap + 0.08, w: lw, h: 0.45, fontSize: 13 });
  const rx = M + lw + 0.3, rw = W - M - rx;
  const L = ["通常の剛性（Kp＝7）", "剛性が低い条件（Kp＝5）"];
  s.addChart(pres.charts.BAR, [{ name: "現在の方策（3シード、408回）", labels: L, values: [99.0, 7.8] },
    { name: "改良した方策（6シード、816回）", labels: L, values: [99.3, 78.8] }], chartBase({
    x: rx, y: 1.1, w: rw, h: 4.2, barDir: "col", chartColors: [LIGHT, BLUE], showValue: true, dataLabelPosition: "outEnd", dataLabelFormatCode: "0.0",
    valAxisMinVal: 0, valAxisMaxVal: 115, valAxisMajorUnit: 25, showLegend: true, legendPos: "b", legendFontSize: 12, catAxisLabelFontSize: 13, dataLabelFontSize: 13,
    title: "仰向けからの成功率［%］（シミュレーション）" }));
  bullets(s, ["通常の剛性：404/408回 → 810/816回", "1シードあたり、実機で記録した仰向けの初期姿勢17個 × 8回 ＝ 136回。シードごとの成功率は67.6〜91.9%",
    { t: "実機では未検証", red: true }], { x: rx, y: 5.4, w: rw, h: 1.6, fontSize: 12.5, gap: 2 });
  s.addNotes(NOTES[20]);
}

// 21 一つの方策：シミュレーションと実機の比較
{
  const s = slide("本編", "一つの方策：シミュレーションと実機の比較");
  const y = srVideo(s, "SR_unified");
  bullets(s, ["同じ方策・同じ指令（停止→前進0.3 m/s）",
    { t: "四脚で歩行し、手で押されて仰向けに転倒しても、約4秒で起き上がって歩行を再開（シミュレーションでは4.4秒）", red: true },
    "これまでは起き上がりと歩行の二つの方策を切り替えていた → 一つの方策に統合"],
    { x: M, y: y + 0.15, w: CW, h: 7.0 - y - 0.15, fontSize: 16, gap: 4 });
  s.addNotes(NOTES[21]);
}

// 22 一つの方策：報酬の混合
{
  const s = slide("本編", "一つの方策：報酬の混合");
  text(s, [{ text: "これまで：", options: { bold: true } }, { text: "起き上がりの方策 → 目標関節角の固定 → 歩行の方策、と切り替え（歩行中に転倒すると人が置き直す）" }],
    { x: M, y: 1.1, w: CW, h: 0.4, fontSize: 15 });
  text(s, [{ text: "今回：", options: { bold: true, color: RED } }, { text: "一つの方策で、倒れていれば起き上がり、立っていれば指令どおりに歩行", options: { bold: true, color: RED } }],
    { x: M, y: 1.5, w: CW, h: 0.4, fontSize: 15 });
  const lw = 7.0;
  head(s, "立っている度合い α（0〜1）", M, 2.05, lw, { fontSize: 17 });
  text(s, [{ text: "α ＝ a_u × a_h", options: { bold: true, breakLine: true } },
    { text: "a_u ＝ clip((u − 0.90) / (0.966 − 0.90), 0, 1)　… u：胸の向き", options: { breakLine: true } },
    { text: "a_h ＝ clip((h − 0.12) / (0.175 − 0.12), 0, 1)　… h：胴体の高さ［m］", options: { breakLine: true } },
    { text: "成功判定のしきい値に達するとα＝1（clipは0〜1に制限）", options: { color: SUB } }],
    { x: M, y: 2.47, w: lw, h: 1.25, fontSize: 13.5 });
  const rx = M + lw + 0.3, rw = W - M - rx;
  bullets(s, ["α＝0（倒れている）→ 起き上がりの報酬のみ", "α＝1（四脚で立っている）→ 歩行の報酬のみ", "その間は両者を混合"],
    { x: rx, y: 2.5, w: rw, h: 1.2, fontSize: 14, gap: 2 });
  text(s, [{ text: "報酬 ＝ Σ 共通の項目 ＋ (1 − α) × Σ 起き上がりの項目 ＋ α × Σ 歩行の項目", options: { bold: true } }],
    { x: M, y: 3.78, w: CW, h: 0.4, fontSize: 16, color: RED });
  const cy = 4.22, ch = 1.95;
  const col = (x, w, t, items, n2) => {
    rect(s, x, cy, w, ch);
    text(s, t, { x: x + 0.1, y: cy + 0.04, w: w - 0.2, h: 0.32, fontSize: 13.5, bold: true, color: NAVY });
    if (!n2) { text(s, items.join("\n"), { x: x + 0.12, y: cy + 0.38, w: w - 0.24, h: ch - 0.42, fontSize: 11.5 }); return; }
    const h2 = Math.ceil(items.length / 2);
    text(s, items.slice(0, h2).join("\n"), { x: x + 0.12, y: cy + 0.38, w: w / 2 - 0.15, h: ch - 0.42, fontSize: 11.5 });
    text(s, items.slice(h2).join("\n"), { x: x + w / 2, y: cy + 0.38, w: w / 2 - 0.12, h: ch - 0.42, fontSize: 11.5 });
  };
  const c1 = 4.6, c2 = 2.75, c3 = CW - c1 - c2 - 0.3;
  col(M, c1, "共通の項目（αによらない）", ["胸の向き +1.0", "高さ（起き上がり）+2.0", "接地部位 −1.0", "関節速度の上限 −0.5", "可動域の端 −5.0",
    "並進速度の追従 +5.0", "旋回の追従 +1.0", "速度追従誤差 −10", "累積ヨー角誤差 −10"], true);
  col(M + c1 + 0.15, c2, "(1 − α)倍：起き上がりの項目", ["姿勢 +2.0", "成功 +3.0", "起立後の揺れ −2.0", "トルク上限（60%）−10", "行動の変化 −0.005"]);
  col(M + c1 + c2 + 0.3, c3, "α倍：歩行の項目（四脚歩行の残り）", ["生存 +0.5", "足上げ +1.0", "遊脚の膝の曲げ +1.8", "位相どおりの接地 +0.18", "胴体の傾き −5.0", "足裏の水平 −4.5",
    "胴体の高さ（歩行）−3.0", "ロール・ピッチ角速度 −0.2", "上下方向の速度 −0.1", "トルク上限 −12", "行動の変化 −0.02", "行動の2階差分 −0.01", "関節速度 −0.001", "トルクの二乗和 −0.0005"], true);
  text(s, [{ text: "指令への追従を共通の項目にした理由：", options: { bold: true, color: RED } },
    { text: "すべてをαで混合すると、倒れたままの方がペナルティが小さくなり、学習が破綻した（300イテレーションで起き上がりの成功率94%→7%）。倒れている間の速度は0として計算" }],
    { x: M, y: 6.25, w: CW, h: 0.7, fontSize: 13.5 });
  s.addNotes(NOTES[22]);
}

// 23 まとめと今後の課題
{
  const s = slide("本編", "まとめと今後の課題");
  s.addTable([[H("テーマ"), H("成果"), H("課題")],
    [Bd("四脚歩行"), "四脚の姿勢、進行方向の座標系での速度評価、トルク上限のペナルティにより、実機で計108秒歩行（転倒なし）。版の比較は3シードと2σで判定", "実機の前進速度と進行方向をカメラとマーカーで計測"],
    [Bd("起き上がり"), "比例ゲインを実機の剛性に合わせて学習し、実機でうつ伏せ・仰向け・横向きから起き上がり、歩行へ移行。剛性が低い条件の仰向けからの成功率をシミュレーションで78.8%（643/816回）に改善", "改良した方策の実機での検証"],
    [Bd("一つの方策"), "実機で起き上がり、歩行、転倒後の再起き上がりまで一連の動作を確認", "仰向けに置いた場合、実機では12〜13秒かかる（シミュレーションは1〜4.6秒）。原因の調査"]],
    tableOpts({ y: 1.25, colW: [1.9, 6.6, CW - 8.5], rowH: [0.45, 1.1, 1.1, 0.95], fontSize: 16 }));
  text(s, "今後の予定", { x: M, y: 5.2, w: 4, h: 0.4, fontSize: 18, bold: true, color: NAVY });
  bullets(s, ["12/20までに実機実験（歩行の計測、改良した起き上がりの方策の検証）を終え、卒論を仕上げる"], { x: M, y: 5.65, w: CW, h: 0.8, fontSize: 17 });
  s.addNotes(NOTES[23]);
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
  bx(M, 1.6, 2.7, 1.15, "方策", "ニューラルネットワーク\n観測122次元 → 22関節");
  bx(M + 4.3, 1.6, 2.9, 1.15, "シミュレーション", "Genesis。4096体を並列に\n20 msごとに計算");
  bx(M + 4.3, 3.7, 2.9, 1.0, "報酬", "良い動作に加点、\n悪い動作にペナルティ");
  bx(M, 3.7, 2.7, 1.0, "PPO", "報酬が増えるように\n方策を更新");
  arrow(s, M + 2.7, 1.95, M + 4.3, 1.95); text(s, "行動（目標関節角）", { x: M + 2.75, y: 1.6, w: 1.5, h: 0.3, fontSize: 12, color: SUB, align: "center" });
  arrow(s, M + 4.3, 2.45, M + 2.7, 2.45); text(s, "観測", { x: M + 2.75, y: 2.47, w: 1.5, h: 0.3, fontSize: 12, color: SUB, align: "center" });
  arrow(s, M + 5.75, 2.75, M + 5.75, 3.7); arrow(s, M + 4.3, 4.2, M + 2.7, 4.2); arrow(s, M + 1.35, 3.7, M + 1.35, 2.75);
  bullets(s, ["この1周 ＝ 1イテレーション（4096体 × 24周期）。歩行は4000イテレーション、GPU1枚で73〜89分",
    "ドメインランダム化：体ごとに摩擦・質量・重心・関節の原点オフセットを変え、実機との差に対してロバストにする（起き上がりは比例ゲインも）"], { x: M, y: 5.0, w: 7.3, h: 1.8, fontSize: 15 });
  const rx = M + 7.8, rw = CW - 7.8;
  text(s, "実機へは再学習せずに転移", { x: rx, y: 1.6, w: rw, h: 0.4, fontSize: 16, bold: true });
  ["学習した方策（PC、20 ms周期）", "UDP 100 Hz（Meridim90）", "ESP32（改造したファームウェア）", "サーボ22個（目標関節角）"].forEach((c, i) => {
    const y = 2.15 + i * 0.95;
    rect(s, rx, y, rw, 0.58);
    text(s, c, { x: rx, y, w: rw, h: 0.58, fontSize: 14, align: "center", valign: "middle" });
    if (i < 3) arrow(s, rx + rw / 2, y + 0.58, rx + rw / 2, y + 0.95);
  });
}

// A2 四脚歩行の観測（12/4 に本編から移した）
{
  const s = slide("付録", "A2 四脚歩行の観測（122次元）");
  s.addTable([[H("内容"), H("次元"), H("実機での取得方法"), H("目的")],
    ["胴体の角速度", C("3"), "IMU（ジャイロ）", "揺れと回転"],
    ["重力方向（胴体座標系）", C("3"), "IMU", "胴体の傾き"],
    ["指令（前後・左右・旋回）", C("3"), "PCから送信", "進む方向と速度"],
    ["関節角（公称姿勢との差）", C("22"), "サーボの関節角", "現在の姿勢"],
    ["関節速度", C("22"), "関節角の差分から計算", "現在の動き"],
    ["直前と2つ前の行動", C("22 × 2"), "方策の出力を保持", "1周期（20 ms）の遅れがあるため、まだ作用していない行動も与える"],
    ["1周期前の関節速度", C("22"), "保持", "速度の変化（加速度の代わり）"],
    ["歩容の位相（cos・sin）", C("2"), "時刻", "0.5秒周期。どの脚を出すか"],
    [Rd("累積ヨー角誤差"), C("1"), "ジャイロの積分", "直進のため（v25で追加）"],
    [Bd("計"), { text: "122", options: { bold: true, align: "center" } }, "", ""]],
    tableOpts({ y: 1.2, colW: [3.55, 1.05, 2.85, CW - 7.45], rowH: 0.4, fontSize: 14 }));
  bullets(s, ["胴体の速度・摩擦・質量・重心は実機で計測できないため、方策には入れない（学習時のクリティックのみが使用）",
    "学習時は観測ノイズを加える（角速度±0.4 rad/s、関節角±0.05 radなど）→ 実機のセンサ誤差に対するロバスト性"],
    { x: M, y: 6.0, w: CW, h: 1.0, fontSize: 14, gap: 3 });
}

// A3 起き上がりと一つの方策の観測
{
  const s = slide("付録", "A3 起き上がり（184次元）と一つの方策（190次元）の観測");
  const lw = 6.6;
  s.addTable([[H("内容"), H("次元"), H("実機での取得方法")],
    ["胴体の角速度", C("3"), "IMU（ジャイロ）"], ["重力方向", C("3"), "IMU"], ["関節角（公称姿勢との差）", C("22"), "サーボの関節角"],
    ["関節速度", C("22"), "関節角の差分から計算"], ["前回の目標関節角（公称姿勢との差）", C("22"), "保持"],
    ["過去4周期分の角速度・重力方向・関節角", C("28 × 4"), "保持"], [Bd("起き上がりの計"), { text: "184", options: { bold: true, align: "center" } }, ""],
    [{ text: "＋ 指令（前後・左右・旋回）", options: { color: BLUE } }, C("3"), "PCから送信"],
    [{ text: "＋ 歩容の位相（cos・sin）", options: { color: BLUE } }, C("2"), "時刻"],
    [{ text: "＋ 累積ヨー角誤差", options: { color: BLUE } }, C("1"), "ジャイロの積分"],
    [Bd("一つの方策の計"), { text: "190", options: { bold: true, align: "center" } }, ""]],
    tableOpts({ x: M, y: 1.25, w: lw, colW: [3.5, 1.0, lw - 4.5], rowH: 0.42, fontSize: 13.5 }));
  bullets(s, ["起き上がりは指令と位相の代わりに過去4周期分（80 ms）を入れ、動きの変化を与える",
    "一つの方策は、起き上がりの184次元に歩行用の6次元（青）を追加",
    "学習時は観測ノイズ（角速度・重力方向・関節角）とIMUの取り付け誤差（0〜3°）を加える",
    "接地部位や胴体の速度など、実機で計測できない量は入れない"], { x: M + lw + 0.35, y: 1.3, w: CW - lw - 0.35, h: 5.4, fontSize: 15 });
}

// A4 シード
{
  const s = slide("付録", "A4 シードによるばらつき（学習後の方策）");
  bullets(s, ["シードのみを変えると、学習後の方策の差は小さいが、各動作を習得する時期と歩容の特徴が異なる",
    { t: "初めて習得したイテレーション（シード1・2・3）：その場旋回 200・100・300、前進 400・600・500、外乱で転倒しない 2000・1600・1700、膝を大きく振る 2900・3000・3800", sub: true },
    "起き上がりの最終比較（剛性が低い条件）はシード間の差が大きかったため、6シードで評価（右）"], { x: M, y: 1.3, w: CW, h: 2.1, fontSize: 16 });
  s.addChart(pres.charts.BAR, [{ name: "前進速度", labels: ["シード1", "シード2", "シード3"], values: [0.235, 0.229, 0.235] }], chartBase({
    x: M, y: 2.7, w: 5.4, h: 4.1, barDir: "col", chartColors: [GRAY], showValue: true, dataLabelPosition: "outEnd", dataLabelFormatCode: "0.000",
    valAxisMinVal: 0, valAxisMaxVal: 0.3, valAxisMajorUnit: 0.1, valAxisLabelFormatCode: "0.0", showLegend: false, catAxisLabelFontSize: 12, dataLabelFontSize: 12,
    title: "歩行（v31）の前進速度［m/s］" }));
  s.addChart(pres.charts.BAR, [{ name: "成功率", labels: ["1", "2", "3", "4", "5", "6"], values: [67.6, 70.6, 84.6, 81.6, 76.5, 91.9] }], chartBase({
    x: M + 6.0, y: 2.7, w: CW - 6.0, h: 4.1, barDir: "col", chartColors: [BLUE], showValue: true, dataLabelPosition: "outEnd", dataLabelFormatCode: "0.0",
    valAxisMinVal: 0, valAxisMaxVal: 100, valAxisMajorUnit: 25, showLegend: false, catAxisLabelFontSize: 12, dataLabelFontSize: 12,
    title: "改良した起き上がりの方策：剛性が低い条件の仰向け［%］（シードごと136回）" }));
}

// A5 比例ゲインの掃引
{
  const s = slide("付録", "A5 比例ゲインを変えたときの起き上がり（現在の方策）");
  s.addTable([[H("Kp"), H("仰向け（実機の姿勢17個 × 8回）"), H("寝返りの時間（中央値）"), H("うつ伏せ（実機の姿勢20個 × 4回）")],
    ["7（学習範囲の中心）", "98.5〜100%", "3.2〜3.4秒", "100%"], ["6", "73.5〜86.0%", "3.9〜4.0秒", "97.5〜98.8%"],
    ["5", "2.9〜12.5%", "5.1〜5.4秒", "12.5〜36.2%"], ["4", "0%", "7.1〜7.3秒", "0%"], ["3", "0%", "寝返りせず", "0%"]],
    tableOpts({ colW: [2.3, 3.4, 3.0, CW - 8.7], rowH: 0.55, fontSize: 15 }));
  bullets(s, ["シミュレーション、3シードの範囲。判定基準は結果を見る前に決定", "全関節を一様にKp＝5としたモデルは、実機そのものではない",
    "目標関節角の範囲を±0.10 radに広げるだけでも、Kp＝5の仰向けは7.8→93.9%（発生できるトルクが1.25倍。実機では±0.08 radのみ検証）"],
    { x: M, y: 5.0, w: CW, h: 1.8, fontSize: 15 });
}

// A6 一つの方策の結果
{
  const s = slide("付録", "A6 一つの方策の結果（シミュレーションは3シードの平均）");
  s.addChart(pres.charts.BAR, [{ name: "前進速度", labels: ["歩行のみ", "一つの方策", "切り替え"], values: [0.114, 0.157, 0.169] }], chartBase({
    x: M, y: 1.35, w: 4.4, h: 4.3, barDir: "col", chartColors: [GRAY], showValue: true, dataLabelPosition: "outEnd", dataLabelFormatCode: "0.000",
    valAxisMinVal: 0, valAxisMaxVal: 0.2, valAxisMajorUnit: 0.05, valAxisLabelFormatCode: "0.00", showLegend: false, catAxisLabelFontSize: 12, dataLabelFontSize: 12,
    title: "前進速度［m/s］（Kp＝7）" }));
  const L = ["通常の剛性\nうつ伏せ", "通常の剛性\n仰向け", "剛性が低い\n仰向け", "剛性が低い\nうつ伏せ"];
  s.addChart(pres.charts.BAR, [{ name: "一つの方策", labels: L, values: [100, 99.5, 44.9, 10.4] }, { name: "切り替え", labels: L, values: [100, 100, 91.4, 93.7] }],
    chartBase({ x: M + 4.6, y: 1.35, w: 7.53, h: 4.3, barDir: "col", chartColors: [BLUE, "A6A6A6"], showValue: true, dataLabelPosition: "outEnd", dataLabelFormatCode: "0.0",
      valAxisMinVal: 0, valAxisMaxVal: 110, valAxisMajorUnit: 25, showLegend: true, legendPos: "t", catAxisLabelFontSize: 12, dataLabelFontSize: 12,
      title: "起き上がりの成功率［%］" }));
  bullets(s, ["改良した起き上がりの方策から4000イテレーション追加学習（初期状態は半分が転倒姿勢、半分が四脚の姿勢）。案を1つずつ変えて各3シードで学習し、4つ目の案で事前に定めた基準（前進速度0.15 m/s以上・転倒0、通常の剛性での起き上がり95%以上）を満たした。ただし、性能は切り替え方式の方がまだ高い",
    "実機（7回）：うつ伏せから5回とも1.4〜3.6秒で四脚の姿勢に到達し、前進・旋回も指令どおり。押されて仰向けに転倒しても約4秒で再び起き上がった。仰向けに置いた場合は12〜13秒",
    "「歩行のみ」は四脚歩行の方策（Kp＝25で学習）をKp＝7で実行した値"], { x: M, y: 5.7, w: CW, h: 1.35, fontSize: 12.5, gap: 2 });
}

// A7 実機とシミュレーションの切り分け
{
  const s = slide("付録", "A7 一つの方策：実機の姿勢をシミュレーションで再現した結果");
  s.addImage({ path: path.join(FIG, "fig2_real_pose_sim.png"), x: M, y: 1.3, w: 7.0, h: 7.0 * 1646 / 2148 });
  bullets(s, ["仰向けに置いた場合：シミュレーション4.6・4.1秒、実機13.7・14.0秒", "押されて仰向けに転倒した場合：シミュレーション3.0〜3.9秒、実機3.5〜4.0秒（ほぼ同じ）",
    "実機の2回は、横向きで上側の腕を伸ばしたまま約5秒停止（近くに電源コード）", "要因の候補：電源コード、床、サーボ、IMU（いずれも未検証）"],
    { x: M + 7.3, y: 1.4, w: CW - 7.3, h: 5.3, fontSize: 15 });
}

// A8 用語
{
  const s = slide("付録", "A8 用語");
  const rows = [["方策", "観測から22関節の目標関節角を出力するニューラルネットワーク"], ["報酬", "動作の良し悪しを数値化したもの。各周期で報酬項目 × 重み × 0.02 sを加算"],
    ["イテレーション", "4096体を24周期実行し、PPOで方策を更新する1回"], ["シード", "学習で使う乱数の初期値"],
    ["比例ゲイン（Kp）", "シミュレーションのPD制御で、偏差1 radあたりのトルク［N·m/rad］。実機のサーボの性質は「剛性」と呼ぶ"],
    ["目標関節角の範囲", "目標関節角を現在の関節角から離せる幅（起き上がりは±0.08 rad）"], ["剛性が低い条件", "全関節をKp＝5としたシミュレーション（通常は7）。実機で仰向けから起き上がれなかったときと同様の失敗が生じる"],
    ["u（胸の向き）", "四脚・うつ伏せで+1、横向き0、仰向け−1"], ["α（立っている度合い）", "clip((u − 0.90) / 0.066) × clip((h − 0.12) / 0.055)。hは胴体の高さ"],
    ["2σの判定", "版の差がシード間の標準偏差σの2倍を超えた場合のみ差があると判定"],
    ["カリキュラム学習", "易しい初期状態から段階的に難しくする学習方法（起き上がりのL0→L3）"], ["左右対称のデータ拡張", "収集した経験を左右反転したものも学習に使う方法"]];
  s.addTable([[H("用語"), H("意味")], ...rows], tableOpts({ colW: [2.9, CW - 2.9], fontSize: 13, rowH: 0.42 }));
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
