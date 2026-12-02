// 12/4（金）のゼミの発表のスライド（.pptx）を作る（2026-12-03。同日に 2 回作り直した）。
//
// 本人の指示（12/3）:
//  - 情報を絞る。本編は「前回までの振り返り・歩行の現状・起き上がりの解説・起き上がりの現状・1 つの方策の解説と現状・
//    まとめと課題」。重要なところだけ詳しく、映像を多めに。細かい表は付録（質疑のときだけ出す）。
//  - AI っぽい飾り（札・色の箱・大きな数字）はやめ、大学生が作ったようなシンプルな作りにする。
// 数値の出典は docs/Seminar_20261204_plan.md（§3.5 の動画の表と §5 の想定問答）。
// 出力: media/videos/seminar_20261204/ゼミ_20261204_進捗報告.pptx（動画を埋め込む。シミュの機体と実機の動画を含むので
//       git に入れない。どこにもアップロードしない）。動画の切り出しと表紙のこまは同じフォルダーの clips/。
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
    { placeholder: { options: { name: "title", type: "title", x: M, y: 0.35, w: CW, h: 0.75, fontFace: FONT, fontSize: 28, bold: true,
      color: NAVY, align: "left", valign: "middle", margin: 0, lang: "ja-JP" }, text: "" } },
  ],
  slideNumber: { x: W - M - 0.8, y: 7.0, w: 0.8, h: 0.3, fontFace: FONT, fontSize: 12, color: GRAY, align: "right" },
});
pres.defineSlideMaster({ title: "PLAIN", background: { color: "FFFFFF" }, objects: [] });

// ---- 道具 ----
const T = (o) => Object.assign({ fontFace: FONT, lang: "ja-JP", isTextBox: true, margin: 0, color: INK, fontSize: 20, valign: "top" }, o);
function text(s, str, o) { s.addText(str, T(o)); }
// 箇条書き。項目は文字列か { t, red, sub, bold }。sub は 1 段下げ
function bullets(s, items, o) {
  const runs = items.map((it, i) => {
    const r = typeof it === "string" ? { t: it } : it;
    return { text: r.t, options: { bullet: r.sub ? { indent: 14 } : { indent: 16 }, indentLevel: r.sub ? 1 : 0, breakLine: i < items.length - 1,
      paraSpaceAfter: 8, color: r.red ? RED : (r.sub ? SUB : INK), bold: !!(r.red || r.bold), fontSize: r.sub ? (o.fontSize || 20) - 3 : undefined } };
  });
  text(s, runs, o);
}
function cover(file) { return "data:image/png;base64," + fs.readFileSync(path.join(CLIP, file)).toString("base64"); }
function video(s, key, x, y, w, h, caption, capSize = 14) {
  s.addMedia({ type: "video", path: path.join(CLIP, key + ".mp4"), cover: cover(key + ".png"), x, y, w, h, objectName: key });
  if (caption) text(s, caption, { x, y: y + h + 0.06, w, h: 0.45, fontSize: capSize, color: SUB, align: "center" });
}
function slide(sec, title) {
  const s = pres.addSlide({ masterName: "CONTENT", sectionTitle: sec });
  s.addText(title, { placeholder: "title" });
  return s;
}
function rect(s, x, y, w, h, o = {}) {
  s.addShape(pres.shapes.RECTANGLE, { x, y, w, h, fill: { color: o.fill || "FFFFFF" }, line: { color: o.line || LINE, width: o.lw || 1 } });
}
function arrow(s, x1, y1, x2, y2, color = INK) {
  s.addShape(pres.shapes.LINE, { x: Math.min(x1, x2), y: Math.min(y1, y2), w: Math.abs(x2 - x1), h: Math.abs(y2 - y1),
    flipH: x2 < x1, flipV: y2 < y1, line: { color, width: 1.5, endArrowType: "triangle" } });
}
const chartBase = (o) => Object.assign({
  catAxisLabelFontFace: FONT, catAxisLabelFontSize: 14, catAxisLabelColor: INK,
  valAxisLabelFontFace: FONT, valAxisLabelFontSize: 12, valAxisLabelColor: SUB,
  valGridLine: { color: "D9D9D9", size: 0.5 }, catGridLine: { style: "none" },
  dataLabelFontFace: FONT, dataLabelFontSize: 14, dataLabelColor: INK,
  titleFontFace: FONT, titleFontSize: 15, titleColor: INK, showTitle: true,
  legendFontFace: FONT, legendFontSize: 13, legendColor: INK,
}, o);
const tableOpts = (o) => Object.assign({ x: M, y: 1.4, w: CW, fontFace: FONT, fontSize: 14, color: INK, border: { type: "solid", pt: 0.75, color: "A6A6A6" },
  fill: { color: "FFFFFF" }, rowH: 0.45, valign: "middle", lang: "ja-JP" }, o);
const H = (t) => ({ text: t, options: { bold: true, color: "FFFFFF", fill: { color: NAVY } } });

// =====================================================================================================
// 本編（10 枚、15 分）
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

// 2 今日の内容
{
  const s = slide("本編", "今日の内容");
  text(s, ["前回までの振り返り", "歩行の現状", "起き上がり（解説・現状）", "1 つの方策（解説・現状）", "まとめと今後の課題"].map((t, i, a) =>
    ({ text: t, options: { bullet: { type: "number" }, breakLine: i < a.length - 1, paraSpaceAfter: 18 } })), { x: M + 0.4, y: 1.6, w: CW - 0.8, h: 4.5, fontSize: 26 });
  s.addNotes("今日はこの 5 つです。中心は起き上がりです。");
}

// 3 前回までの振り返り
{
  const s = slide("本編", "前回までの振り返り");
  bullets(s, ["二足歩行用の KHR-3HV を、腕を前脚にして四脚で動かす（22 関節すべてを方策で制御）",
    "シミュレータ（Genesis）で強化学習し、実機ではそのまま動かす"], { x: M, y: 1.3, w: CW, h: 1.0, fontSize: 20 });
  const vw = 5.9, vh = vw * 9 / 16, gap = CW - 2 * vw;
  video(s, "V2_real_walk", M, 2.55, vw, vh, "実機の四脚歩行（10/13）　計 108 秒、転倒なし");
  video(s, "V0_real_getup_1110", M + vw + gap, 2.55, vw, vh, "実機の起き上がり（11/10、仰向けから）");
  s.addNotes("前回までの振り返りです。二足歩行用の KHR-3HV を、腕を前脚にして四脚で動かしています。学習はシミュの中だけで、実機ではそのまま動かします。左が 10/13 の実機の歩行で、合計 108 秒転ばずに歩きました。右が 11/10 の起き上がりで、仰向けから自分で四脚の姿勢に戻ります。");
}

// 4 歩行の現状
{
  const s = slide("本編", "歩行の現状");
  const vw = 6.4, vh = vw * 9 / 16;
  video(s, "V1_sim_walk", M, 1.4, vw, vh, "シミュ（前進 0.3 m/s の指令、実機と同じ方策）");
  const rx = M + vw + 0.4, rw = W - M - rx;
  bullets(s, ["シミュ: 前進 0.233 m/s（指令 0.3 m/s）", "トルク: 99 % 点で最大の 58 %", "実機: 計 108 秒歩行、転倒なし",
    "卒論（中間提出の版）にまとめた"], { x: rx, y: 1.5, w: rw, h: 3.0, fontSize: 19 });
  text(s, [{ text: "報酬のポイント", options: { bold: true, breakLine: true } },
    { text: "トルクが最大の 60 % を超えた分を減点", options: { color: RED, bold: true, breakLine: true } },
    { text: "→ これを外すと、3 シードとも最大トルクに達した", options: {} }], { x: rx, y: 4.0, w: rw, h: 1.4, fontSize: 18 });
  text(s, "残り: 実機の歩いた距離と向きを、カメラで測り直す", { x: M, y: 6.1, w: CW, h: 0.5, fontSize: 18 });
  s.addNotes("歩行は完成していて、卒論の中間提出の版にまとめました。シミュで指令 0.3 に対して 0.233 m/s、トルクは最大の 58 % に収まり、実機で 108 秒転ばずに歩きました。報酬は 18 項ありますが、要点はトルクが最大の 60 % を超えた分を減点することで、これを外すと 3 シードとも最大トルクに達しました。残りは、実機の歩いた距離と向きをカメラで測り直すことです。（報酬の全項は付録 A2）");
}

// 5 起き上がり（解説）
{
  const s = slide("本編", "起き上がり（解説）");
  const vw = 6.4, vh = vw * 608 / 1280;
  video(s, "V4_getup", M, 1.4, vw, vh, "シミュ: いろいろな転び方から起き上がる");
  bullets(s, ["転んだ姿勢から、四脚の姿勢に戻る", "成功: 四脚の姿勢で 1 秒止まる（8 秒以内）"], { x: M, y: 4.9, w: vw, h: 1.2, fontSize: 18 });
  const rx = M + vw + 0.5, rw = W - M - rx;
  text(s, "報酬は 3 段階", { x: rx, y: 1.4, w: rw, h: 0.45, fontSize: 20, bold: true });
  const steps = ["① 胸を下に向ける（仰向けなら寝返り）", "② 胴体を持ち上げる", "③ 四脚の姿勢で止まる"];
  steps.forEach((t, i) => {
    const y = 2.05 + i * 1.15;
    rect(s, rx, y, rw, 0.7);
    text(s, t, { x: rx + 0.2, y, w: rw - 0.4, h: 0.7, fontSize: 19, valign: "middle" });
    if (i < 2) arrow(s, rx + rw / 2, y + 0.7, rx + rw / 2, y + 1.15);
  });
  text(s, "前の段ができるまで、次の段の点は入らない（お尻だけ上げる、などのずるを防ぐ）", { x: rx, y: 5.6, w: rw, h: 0.9, fontSize: 16, color: RED });
  s.addNotes("起き上がりは、転んだ姿勢から四脚の姿勢に戻る動きです。報酬は 3 段階で、胸を下に向ける、胴体を持ち上げる、四脚の姿勢で止まる、の順に点が入ります。前の段ができるまで次の段の点は入らないので、お尻だけ上げる、のようなずるを防げます。四脚の姿勢で 1 秒止まれば成功です。（報酬の全項は付録 A3）");
}

// 6 起き上がり（現状）① 課題
{
  const s = slide("本編", "起き上がり（現状）① 課題");
  const lw = 5.8;
  bullets(s, ["11/10 の実機: 成功（寝返り 2.3〜2.5 秒）", "11/13 の実機: 5 回とも失敗",
    { t: "寝返りが遅い（5〜7 秒）か、寝返れない", sub: true }, "シミュでは同じ姿勢から 99 % 成功", { t: "→ シミュの中では差が見えない", sub: true }],
    { x: M, y: 1.5, w: lw, h: 3.6, fontSize: 19 });
  const rx = M + lw + 0.3, rw = W - M - rx;
  s.addChart(pres.charts.BAR, [{ name: "仰向け", labels: ["7（普段）", "6", "5"], values: [99.0, 81.8, 7.8] }], chartBase({
    x: rx, y: 1.35, w: rw, h: 4.2, barDir: "col", chartColors: [BLUE], showValue: true, dataLabelPosition: "outEnd", dataLabelFormatCode: "0",
    valAxisMinVal: 0, valAxisMaxVal: 110, valAxisMajorUnit: 20, showLegend: false, barGapWidthPct: 80,
    title: "シミュで比例ゲイン（関節の硬さ）を下げたときの仰向けの成功 [%]" }));
  text(s, "比例ゲイン 5 では寝返りが 5 秒以上に遅れて失敗 → 実機の失敗と同じ形\nこれを「サーボが弱い日」としてシミュで評価することにした",
    { x: M, y: 5.75, w: CW, h: 0.9, fontSize: 18, color: RED, bold: true });
  s.addNotes("課題は、実機で起き上がれない日があることです。11/10 は 2.3〜2.5 秒で寝返って成功しましたが、11/13 は寝返りが遅いか寝返れず、5 回とも失敗しました。シミュでは同じ姿勢から 99 % 成功するので、シミュの中では差が見えません。そこでシミュの比例ゲイン、つまり関節の硬さを下げてみると、5 で寝返りが 5 秒以上に遅れて、実機と同じ形で失敗しました。これを「サーボが弱い日」として評価に使うことにしました。値は 3 シードの平均です。（11/13 は途中で腰のねじの緩みを締めた日。聞かれたら答える）");
}

// 7 起き上がり（現状）② 改善
{
  const s = slide("本編", "起き上がり（現状）② 改善");
  const vh = CW * 504 / 1920;
  video(s, "V5_weak_day", M, 1.3, CW, vh, null);
  const y = 1.3 + vh + 0.25;
  bullets(s, ["学習中の関節の硬さを、関節ごとにばらばらに、弱い範囲（4〜9）まで変えた ＋ 長く学習",
    { t: "弱い日の仰向けの成功: 7.8 % → 78.8 %（シミュ、6 シードの平均）", red: true },
    "普段の日（比例ゲイン 7）は 95 % 以上のまま", "実機ではまだ試していない"], { x: M, y, w: CW, h: 2.2, fontSize: 19 });
  text(s, "※ シード: 学習の乱数の種。同じ設定でシードだけ変えて 6 回学習した平均", { x: M, y: 6.75, w: CW - 1, h: 0.35, fontSize: 12, color: SUB });
  s.addNotes("動画は、同じ実機の仰向けの姿勢から、左が今の方策の普段、真ん中が今の方策の弱い日、右が新しい方策の弱い日です。真ん中は寝返りが遅れて間に合いませんが、右は弱い日でも起き上がります。同じ姿勢で 8 回ずつ動かすと 8/8、0/8、7/8 でした。変えたのは、学習中の関節の硬さを関節ごとにばらばらに、より弱い範囲まで変えたことと、長く学習したことです。弱い日の仰向けの成功が 7.8 % から 78.8 % に上がり、普段の日は 95 % 以上のままです。数値は、シード、つまり乱数の種だけを変えて 6 回学習した平均です。実機ではまだ試していません。（試した 15 案は付録 A6）");
}

// 8 1 つの方策（解説）
{
  const s = slide("本編", "1 つの方策（解説）");
  const vw = 6.2, vh = vw * 544 / 960;
  video(s, "V6_unified_sim", M, 1.4, vw, vh, "シミュ: 仰向けから起き上がり、そのまま前進");
  const rx = M + vw + 0.4, rw = W - M - rx;
  bullets(s, ["これまで: 起き上がり用と歩行用の 2 つの方策を切り替えていた", { t: "今回: 1 つの方策で、倒れたら起き上がり、立ったら歩く", red: true },
    "立っている度合い α（胴体の向きと高さから 0〜1）で報酬を切り替える", { t: "α = 0（倒れている）: 起き上がりの報酬", sub: true }, { t: "α = 1（立っている）: 歩行の報酬", sub: true },
    "卒論には入れていない（興味で進めている）"], { x: rx, y: 1.5, w: rw, h: 5.2, fontSize: 19 });
  s.addNotes("ここからは卒論に入れていない、興味で進めている課題です。11/10 の実機では、起き上がり用の方策で立ってから歩行用の方策に切り替えていましたが、今回は 1 つの方策で、倒れたら起き上がり、立ったらそのまま歩くようにしました。胴体の向きと高さから立っている度合い α を作り、倒れているときは起き上がりの報酬、立っているときは歩行の報酬で学習します。");
}

// 9 1 つの方策（現状）
{
  const s = slide("本編", "1 つの方策（現状）");
  const vh = 3.75, wa = vh * 540 / 960, wb = vh * 16 / 9;
  video(s, "V7a_real_prone_walk", M, 1.35, wa, vh, "うつ伏せ → 前進", 13);
  video(s, "V7b_real_push", M + wa + 0.3, 1.35, wb, vh, "押されて倒れても、起き上がって歩き直す", 13);
  const rx = M + wa + wb + 0.6, rw = W - M - rx;
  text(s, "実機（11/25、7 回）", { x: rx, y: 1.4, w: rw, h: 0.45, fontSize: 18, bold: true });
  bullets(s, ["うつ伏せから 5 回とも成功（1.4〜3.6 秒）", "前進・旋回も指令どおり"], { x: rx, y: 1.95, w: rw, h: 2.5, fontSize: 17 });
  bullets(s, [{ t: "仰向けから: 2 回とも成功、ただし 12〜13 秒かかる（シミュは約 3 秒）", red: true },
    "遅い原因は実機とシミュの差（実機の姿勢をシミュに置くと速く起きる）。調査中"], { x: M, y: 5.75, w: CW, h: 1.2, fontSize: 18 });
  s.addNotes("11/25 に実機で 7 回動かしました。うつ伏せからは 5 回とも数秒で四脚になって歩き出し、押されて倒れても起き上がって歩き直しました。弱いところは、置いた仰向けから 12〜13 秒かかったことです。実機の姿勢をシミュに置くと 3〜5 秒で起きるので、姿勢ではなく実機とシミュの差です。原因はまだ調べているところです。");
}

// 10 まとめと今後の課題
{
  const s = slide("本編", "まとめと今後の課題");
  s.addTable([[H(""), H("できたこと"), H("今後の課題")],
    ["歩行", "実機で 108 秒、転倒なし。卒論にまとめた", "実機の距離・向きをカメラで測り直す"],
    ["起き上がり", "弱い日の仰向け 7.8 % → 78.8 %（シミュ）", "実機で確かめる"],
    ["1 つの方策", "実機で、起き上がり → 歩行 → 押し、までつながった", "仰向けからが遅い（原因を調べる）"]],
    tableOpts({ y: 1.45, colW: [2.0, 5.3, CW - 7.3], rowH: 0.8, fontSize: 18 }));
  text(s, "相談", { x: M, y: 4.85, w: CW, h: 0.45, fontSize: 20, bold: true });
  bullets(s, ["1 つの方策を卒論に入れるか（案: 今後の課題として 1〜2 ページ）", "12/20 の実験の凍結までの、実機を使う時間"], { x: M, y: 5.35, w: CW, h: 1.2, fontSize: 18 });
  s.addNotes("まとめです。歩行は卒論にまとめ、残りは実機の測り直しです。起き上がりは、弱い日の仰向けをシミュで 7.8 % から 78.8 % に上げたので、次は実機で確かめます。1 つの方策は実機でつながりましたが、仰向けからが遅いのが課題です。相談したいのは、1 つの方策を卒論に入れるかと、12/20 の凍結までの実機の時間です。");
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
    { t: "1 シードで判断すると、18 版のうち 13 版で 2σ 以上ずれた", sub: true }], { x: M, y: 1.35, w: CW, h: 2.1, fontSize: 16 });
  s.addChart(pres.charts.BAR, [{ name: "前進", labels: ["シード 1", "シード 2", "シード 3"], values: [0.235, 0.229, 0.235] }], chartBase({
    x: M, y: 3.5, w: 3.6, h: 3.3, barDir: "col", chartColors: [GRAY], showValue: true, dataLabelPosition: "outEnd", dataLabelFormatCode: "0.000",
    valAxisMinVal: 0, valAxisMaxVal: 0.3, valAxisMajorUnit: 0.1, valAxisLabelFormatCode: "0.0", showLegend: false, catAxisLabelFontSize: 12, dataLabelFontSize: 12,
    title: "歩行の前進 [m/s]" }));
  s.addChart(pres.charts.BAR, [{ name: "成功", labels: ["1", "2", "3", "4", "5", "6"], values: [67.6, 70.6, 84.6, 81.6, 76.5, 91.9] }], chartBase({
    x: M + 3.8, y: 3.5, w: 3.6, h: 3.3, barDir: "col", chartColors: [BLUE], showValue: true, dataLabelPosition: "outEnd", dataLabelFormatCode: "0",
    valAxisMinVal: 0, valAxisMaxVal: 100, valAxisMajorUnit: 25, showLegend: false, catAxisLabelFontSize: 12, dataLabelFontSize: 12,
    title: "弱い日の仰向け [%]" }));
  const rx = M + 7.7, rw = CW - 7.7;
  video(s, "V3_seeds", rx, 3.6, rw, rw * 9 / 16, "同じ設定の 3 シード（学習 300 回目）", 12);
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
  bullets(s, ["先に決めた基準（歩行 0.15 m/s 以上・転倒 0、普段の起き上がり 95 % 以上）を 5 つ目の案で満たした。ただし切り替える方式がまだ上",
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
    ["u（胴体の向き）", "四脚・うつ伏せで +1、横向き 0、仰向け −1"], ["α（立っている度合い）", "clip((u − 0.90) / 0.066) × clip((h − 0.12) / 0.055)。h は胴体の高さ"]];
  s.addTable([[H("言葉"), H("意味")], ...rows], tableOpts({ colW: [2.9, CW - 2.9], fontSize: 14, rowH: 0.5 }));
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
