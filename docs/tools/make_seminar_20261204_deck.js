// 12/4（金）のゼミの発表のスライド（.pptx）を作る（2026-12-03）。
//
// 組み立ては docs/Seminar_20261204_plan.md（本編 16 枚・動画 V1〜V8・付録）。数値はそこに書いた出典から写した。
// 出力: media/videos/seminar_20261204/ゼミ_20261204_進捗報告.pptx（動画を埋め込む。シミュの機体と実機の動画を含むので
//       git に入れない。どこにもアップロードしない、12/3 本人の決定）。
// 動画の切り出しと表紙のこまは media/videos/seminar_20261204/clips/（V5 は getup/tools/weak_day_video.py で作った）。
//
//   NODE_PATH=<pptxgenjs のある node_modules> node docs/tools/make_seminar_20261204_deck.js
//
// 本文の日本語は「Yu Gothic」（Windows・Mac の Office にある）を明示する。

const path = require("path");
const fs = require("fs");
const pptxgen = require("pptxgenjs");

const ROOT = path.resolve(__dirname, "..", "..");
const CLIP = path.join(ROOT, "media/videos/seminar_20261204/clips");
const FIG = path.join(ROOT, "media/seminar_20261204");
const OUT = path.join(ROOT, "media/videos/seminar_20261204/ゼミ_20261204_進捗報告.pptx");

// ---- 色（意味ごとに固定。plan §4 の 8） ----
const INK = "1F2933", SUB = "4B5563", MUTE = "8A94A0", LINE = "D5DBE1", TINT = "F3F6F7";
const TEAL = "0F766E", TEAL_L = "E3F1EF", DARK = "102E2B";
const BLUE = "2563EB", BLUE_L = "E8EFFD";       // 仰向け
const ORANGE = "EA580C", ORANGE_L = "FDEEE5";   // うつ伏せ・サーボが弱い日
const GREEN = "15803D", RED = "B91C1C", GRAY = "6B7280", GRAY_L = "EEF0F2";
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
    { placeholder: { options: { name: "title", type: "title", x: M, y: 0.74, w: CW, h: 1.12, fontFace: FONT, fontSize: 25, bold: true,
      color: INK, align: "left", valign: "top", margin: 0, lang: "ja-JP" }, text: "" } },
    { text: { text: "12/4 ゼミ　進捗報告", options: { x: M, y: 7.08, w: 4, h: 0.28, fontFace: FONT, fontSize: 10, color: MUTE, margin: 0 } } },
  ],
  slideNumber: { x: W - M - 0.8, y: 7.08, w: 0.8, h: 0.28, fontFace: FONT, fontSize: 10, color: MUTE, align: "right" },
});
pres.defineSlideMaster({ title: "DARK", background: { color: DARK }, objects: [] });

// ---- 道具 ----
const T = (o) => Object.assign({ fontFace: FONT, lang: "ja-JP", isTextBox: true, margin: 0, color: INK, fontSize: 15, valign: "top" }, o);
function text(s, str, o) { s.addText(str, T(o)); }
function pill(s, label, color = TEAL) {
  const w = 0.32 + label.length * 0.16;
  s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x: M, y: 0.32, w, h: 0.3, rectRadius: 0.15, fill: { color }, line: { color } });
  text(s, label, { x: M, y: 0.32, w, h: 0.3, fontSize: 12, bold: true, color: "FFFFFF", align: "center", valign: "middle" });
}
function box(s, x, y, w, h, fill = TINT, lineColor = null) {
  s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x, y, w, h, rectRadius: 0.08, fill: { color: fill }, line: { color: lineColor || fill, width: lineColor ? 1.25 : 0 } });
}
function card(s, x, y, w, h, title, lines, o = {}) {
  box(s, x, y, w, h, o.fill || TINT, o.line);
  const pad = 0.18;
  text(s, title, { x: x + pad, y: y + 0.14, w: w - 2 * pad, h: 0.36, fontSize: o.titleSize || 15, bold: true, color: o.titleColor || INK });
  if (lines && lines.length) {
    const runs = lines.map((l, i) => {
      const r = typeof l === "string" ? { text: l, options: {} } : l;
      r.options = Object.assign({ bullet: o.bullet === false ? false : { indent: 12 }, breakLine: i < lines.length - 1, paraSpaceAfter: 3 }, r.options);
      return r;
    });
    text(s, runs, { x: x + pad, y: y + 0.52, w: w - 2 * pad, h: h - 0.62, fontSize: o.size || 13, color: o.color || INK });
  }
}
function arrow(s, x1, y1, x2, y2, color = MUTE, width = 1.75) {
  s.addShape(pres.shapes.LINE, { x: Math.min(x1, x2), y: Math.min(y1, y2), w: Math.abs(x2 - x1), h: Math.abs(y2 - y1),
    flipH: x2 < x1, flipV: y2 < y1, line: { color, width, endArrowType: "triangle" } });
}
function cover(file) { return "data:image/png;base64," + fs.readFileSync(path.join(CLIP, file)).toString("base64"); }
function video(s, key, x, y, w, h, caption) {
  s.addMedia({ type: "video", path: path.join(CLIP, key + ".mp4"), cover: cover(key + ".png"), x, y, w, h, objectName: key });
  if (caption) text(s, caption, { x, y: y + h + 0.06, w, h: 0.5, fontSize: 11, color: SUB });
}
function img(s, file, x, y, w, h, o = {}) { s.addImage(Object.assign({ path: file, x, y, w, h }, o)); }
function content(sec, label, title, color) {
  const s = pres.addSlide({ masterName: "CONTENT", sectionTitle: sec });
  pill(s, label, color);
  s.addText(title, { placeholder: "title" });
  return s;
}
const chartBase = (o) => Object.assign({
  catAxisLabelFontFace: FONT, catAxisLabelFontSize: 11, catAxisLabelColor: SUB,
  valAxisLabelFontFace: FONT, valAxisLabelFontSize: 10, valAxisLabelColor: MUTE,
  valGridLine: { color: "E5E9ED", size: 0.5 }, catGridLine: { style: "none" },
  dataLabelFontFace: FONT, dataLabelFontSize: 11, dataLabelColor: INK,
  titleFontFace: FONT, titleFontSize: 13, titleColor: INK, showTitle: true,
  legendFontFace: FONT, legendFontSize: 11, legendColor: SUB,
}, o);

// =====================================================================================================
// S1 表紙
// =====================================================================================================
pres.addSection({ title: "本編" });
{
  const s = pres.addSlide({ masterName: "DARK", sectionTitle: "本編" });
  img(s, path.join(CLIP, "V2_real_walk.png"), 7.35, 0, 5.983, 7.5, { sizing: { type: "cover", w: 5.983, h: 7.5 } });
  text(s, "進捗報告　2026 年 12 月 4 日（金）ゼミ", { x: M, y: 1.35, w: 6.4, h: 0.4, fontSize: 15, color: "9FD5CE" });
  text(s, "二足歩行用の小型ヒューマノイドで、四脚歩行と起き上がりを学習し、実機で動かす", { x: M, y: 1.95, w: 6.4, h: 2.3, fontSize: 32, bold: true, color: "FFFFFF" });
  text(s, "KHR-3HV・Genesis・PPO　｜　範囲: 11/11〜12/2", { x: M, y: 4.5, w: 6.4, h: 0.4, fontSize: 14, color: "C9D3D1" });
  text(s, "（所属・氏名）", { x: M, y: 5.6, w: 6.4, h: 0.4, fontSize: 16, color: "FFFFFF" });
  text(s, "写真: 実機の四脚歩行（10/13）", { x: 7.5, y: 7.05, w: 5.6, h: 0.3, fontSize: 10, color: "FFFFFF" });
  s.addNotes("前回のゼミのあとの進捗（11/11〜12/2）を報告します。前回いただいた質問（シードとは何か、報酬の中身、シミュの映像）には、本編の前半で答えます。");
}

// =====================================================================================================
// S2 研究の全体
// =====================================================================================================
{
  const s = content("本編", "全体", "二足歩行用の KHR-3HV のまま、腕を前脚にして四脚で歩き、転んでも起き上がる方策を学習して、実機で動かす");
  video(s, "V1_sim_walk", M, 2.05, 5.95, 3.35, "シミュ（Genesis）: 前進 0.3 m/s の指令。実機と同じ方策（歩行 v31 のシード 2）");
  video(s, "V2_real_walk", M + 6.18, 2.05, 5.95, 3.35, "実機（10/13）: 学習し直さずに同じ方策を動かした。5 回・合計 108 秒、転倒なし");
  const chips = ["22 関節すべてを 1 つの方策で動かす", "学習はシミュの中だけ。実機ではそのまま動かす", "四脚が二足より優れている、とは言っていない"];
  chips.forEach((c, i) => {
    const x = M + i * (CW / 3), w = CW / 3 - 0.2;
    box(s, x, 6.05, w, 0.62, TEAL_L);
    text(s, c, { x: x + 0.15, y: 6.05, w: w - 0.3, h: 0.62, fontSize: 13, color: INK, valign: "middle" });
  });
  s.addNotes("左がシミュ、右が実機です。同じ方策を、学習し直さずに実機で動かしています。22 関節すべてを方策が動かします。目的は、二足歩行のために作られた機体のままで四脚歩行を獲得できることを示すことで、四脚が二足より優れているとは主張していません。（Q1〜Q3）");
}

// =====================================================================================================
// S3 今日の話
// =====================================================================================================
{
  const s = content("本編", "今日の話", "今日伝えたいことは 3 つ。その前に、前回いただいた質問（シード・報酬・シミュの映像）に答える");
  const items = [
    ["0", "方法", "何を学習しているか、報酬は何か、シードとは何か（前回の質問への答え）", TEAL],
    ["1", "卒論", "主張は 2 つで、中間提出の版（v20、61 ページ）にまとまった", TEAL],
    ["2", "起き上がり", "サーボが弱い日の仰向けの成功を 7.8 % → 78.8 % に（シミュ、6 シードの平均）。実機はこれから", TEAL],
    ["3", "1 つの方策（論文外）", "実機で、起き上がり → 歩行 → 押されても起き直す、までつながった。卒論に入れるかを相談したい", GRAY],
  ];
  items.forEach(([n, h, b, c], i) => {
    const col = i % 2, row = Math.floor(i / 2);
    const x = M + col * (CW / 2 + 0.1), y = 2.1 + row * 2.35, w = CW / 2 - 0.1, hh = 2.1;
    box(s, x, y, w, hh, i === 0 ? TEAL_L : TINT);
    s.addShape(pres.shapes.OVAL, { x: x + 0.25, y: y + 0.3, w: 0.75, h: 0.75, fill: { color: c }, line: { color: c } });
    text(s, n, { x: x + 0.25, y: y + 0.3, w: 0.75, h: 0.75, fontSize: 26, bold: true, color: "FFFFFF", align: "center", valign: "middle" });
    text(s, h, { x: x + 1.25, y: y + 0.3, w: w - 1.45, h: 0.45, fontSize: 19, bold: true });
    text(s, b, { x: x + 1.25, y: y + 0.85, w: w - 1.45, h: 1.1, fontSize: 15, color: SUB });
  });
  s.addNotes("今日は 3 つ伝えます。その前に、前回いただいた「シードとは何か」「報酬関数はどうなっているか」「シミュの映像はないのか」に、方法の 4 枚で答えます。");
}

// =====================================================================================================
// S4 方法 1: 学習の仕組み
// =====================================================================================================
{
  const s = content("本編", "方法 1/4", "シミュの中で 4096 体を同時に動かし、報酬の合計が大きくなるように、方策（ニューラルネットワーク）を少しずつ直す");
  // 学習の輪
  const bx = (x, y, w, h, t1, t2, fill, lc) => { box(s, x, y, w, h, fill, lc); text(s, [{ text: t1, options: { bold: true, fontSize: 16, breakLine: true } }, { text: t2, options: { fontSize: 12, color: SUB } }], { x: x + 0.15, y: y + 0.12, w: w - 0.3, h: h - 0.2, align: "center" }); };
  bx(M, 2.15, 2.7, 1.15, "方策", "ニューラルネットワーク\n観測 122 次元 → 22 関節", TEAL_L, TEAL);
  bx(M + 4.3, 2.15, 2.9, 1.15, "シミュ（Genesis）", "4096 体を同時に\n20 ms ごとに進める", TINT, LINE);
  bx(M + 4.3, 4.15, 2.9, 1.0, "報酬（S5・S6）", "良い動きに点、悪い動きに罰", ORANGE_L, ORANGE);
  bx(M, 4.15, 2.7, 1.0, "PPO", "報酬が増えるように\n方策を少し直す", TINT, LINE);
  arrow(s, M + 2.7, 2.5, M + 4.3, 2.5, TEAL); text(s, "行動 → 目標角", { x: M + 2.75, y: 2.15, w: 1.5, h: 0.3, fontSize: 11, color: SUB, align: "center" });
  arrow(s, M + 4.3, 2.98, M + 2.7, 2.98, TEAL); text(s, "観測", { x: M + 2.75, y: 3.0, w: 1.5, h: 0.3, fontSize: 11, color: SUB, align: "center" });
  arrow(s, M + 5.75, 3.3, M + 5.75, 4.15, MUTE);
  arrow(s, M + 4.3, 4.65, M + 2.7, 4.65, MUTE); text(s, "24 周期分", { x: M + 2.75, y: 4.68, w: 1.5, h: 0.3, fontSize: 11, color: SUB, align: "center" });
  arrow(s, M + 1.35, 4.15, M + 1.35, 3.3, MUTE);
  text(s, [{ text: "この輪の 1 周 = 1 イテレーション。", options: { bold: true } }, { text: "歩行は 4000 回（GPU 1 枚で 1 本 73〜89 分）。体ごとに摩擦・質量・重心・関節の 0 点・比例ゲインを変えて（個体差）、実機との差に強くする。" }],
    { x: M, y: 5.35, w: 7.2, h: 0.8, fontSize: 13, color: INK });
  // 実機への持ち出し
  const rx = M + 7.75, rw = CW - 7.75;
  box(s, rx, 2.15, rw, 4.0, TINT);
  text(s, "実機へは、学習し直さずに持ち出す", { x: rx + 0.2, y: 2.27, w: rw - 0.4, h: 0.35, fontSize: 14, bold: true });
  const chain = ["学習した方策（PC で 20 ms ごと）", "UDP で 100 Hz（Meridim90）", "ESP32（改造したファーム）", "サーボ 22 個（目標角）"];
  chain.forEach((c, i) => {
    const y = 2.8 + i * 0.82;
    box(s, rx + 0.35, y, rw - 0.7, 0.52, "FFFFFF", LINE);
    text(s, c, { x: rx + 0.45, y, w: rw - 0.9, h: 0.52, fontSize: 13, align: "center", valign: "middle" });
    if (i < chain.length - 1) arrow(s, rx + rw / 2, y + 0.52, rx + rw / 2, y + 0.82, MUTE, 1.5);
  });
  // 言葉
  const defs = [["方策", "観測から目標角を出す関数"], ["報酬", "動きの良し悪しを点にしたもの"], ["イテレーション", "動かして直す 1 回"], ["比例ゲイン", "ずれ 1 rad あたりのトルク（シミュ）。実機の硬さは「剛性」"]];
  defs.forEach(([k, v], i) => {
    const w = (CW - 0.45) / 4, x = M + i * (w + 0.15);
    text(s, [{ text: k + "　", options: { bold: true, color: TEAL } }, { text: v, options: { color: SUB } }], { x, y: 6.3, w, h: 0.62, fontSize: 12 });
  });
  s.addNotes("方策はニューラルネットワークで、観測（胴体の傾き・角速度、関節角・関節速度、指令など 122 次元）から、22 関節の目標角を 20 ms ごとに出します。シミュで 4096 体を同時に 24 周期動かし、報酬を集めて、PPO で方策を少し直す。これが 1 イテレーションで、歩行は 4000 回です。比例ゲインはシミュの PD 制御の値で、実機のサーボの硬さは剛性と呼び分けます。学習が終わった方策は、学習し直さずに PC で動かし、UDP で ESP32 に送ります。（Q3・Q36・Q40）");
}

// =====================================================================================================
// S5 方法 2: 歩行の報酬
// =====================================================================================================
{
  const s = content("本編", "方法 2/4", "歩行の報酬は 18 項の重み付きの和。卒論の中心は「トルクが最大トルクの 60 % を超えた分の罰」");
  const groups = [
    ["指令どおりに動く（加点）", ["並進速度の追従　5.0", "旋回の追従　1.0", "生存　0.5"], TEAL_L, null],
    ["歩き方を作る（加点）", ["足上げ　1.0", "遊脚の膝の曲げ　1.8", "位相どおりの接地（トロット）　0.18"], TEAL_L, null],
    ["まっすぐ進み、姿勢を保つ（罰）", ["速度追従誤差 −10、累積ヨー角誤差 −10", "胴体の傾き −5、足裏の水平 −4.5、高さ −3", "ロール・ピッチの角速度 −0.2、上下の速度 −0.1"], TINT, null],
    ["機体を守り、滑らかに動く（罰）", [{ text: "トルク上限　−12（60 % を超えた分の 2 乗）", options: { bold: true, color: ORANGE } }, "行動の変化 −0.02、行動の 2 階差分 −0.01", "関節速度 −0.001、トルクの二乗和 −0.0005"], ORANGE_L, ORANGE],
  ];
  const gw = 3.95, ghs = [1.75, 2.3];
  groups.forEach(([t, l, f, lc], i) => {
    const row = Math.floor(i / 2), x = M + (i % 2) * (gw + 0.2), y = row === 0 ? 2.1 : 2.1 + ghs[0] + 0.15;
    card(s, x, y, gw, ghs[row], t, l, { fill: f, line: lc, size: 12.5 });
  });
  const rx = M + 2 * gw + 0.45, rw = CW - 2 * gw - 0.45;
  box(s, rx, 2.1, rw, 4.6, "FFFFFF", LINE);
  text(s, "式（毎周期 20 ms）", { x: rx + 0.2, y: 2.25, w: rw - 0.4, h: 0.35, fontSize: 14, bold: true });
  text(s, [
    { text: "報酬 = Σ 重み × 項 × 0.02 s", options: { breakLine: true, bold: true } },
    { text: " ", options: { breakLine: true, fontSize: 6 } },
    { text: "速度の追従 = exp(−(指令 − 実際)² / 0.08)", options: { breakLine: true } },
    { text: "差が 0 で 1、離れるほど 0", options: { breakLine: true, color: SUB, fontSize: 12 } },
    { text: " ", options: { breakLine: true, fontSize: 6 } },
    { text: "トルクの罰 = Σ max(|τ| − 0.6 τmax, 0)²", options: { breakLine: true } },
    { text: "最大トルクの 60 % までは罰がない", options: { color: SUB, fontSize: 12 } },
  ], { x: rx + 0.2, y: 2.7, w: rw - 0.4, h: 2.2, fontSize: 13 });
  text(s, [
    { text: "重みは 31 の版で、1 つずつ変えて 3 シードで比べて決めた", options: { bullet: { indent: 12 }, breakLine: true, paraSpaceAfter: 4 } },
    { text: "1 項ずつ外す総点検で、効かない 9 項を外した（27 → 18 項）", options: { bullet: { indent: 12 }, breakLine: true, paraSpaceAfter: 4 } },
    { text: "トルクの罰を外すと、3 シードとも最大トルクに達した", options: { bullet: { indent: 12 }, bold: true } },
  ], { x: rx + 0.2, y: 4.85, w: rw - 0.4, h: 1.8, fontSize: 12.5 });
  text(s, "評価は報酬の値ではなく、前もって決めた指標（前進の速さ・横ずれ・トルクの 99 % 点・転倒）で測る", { x: M, y: 6.42, w: 2 * gw + 0.2, h: 0.5, fontSize: 12, color: SUB });
  s.addNotes("報酬は、毎周期、各項の値に重みと 0.02 秒を掛けて足したものです。18 項を 4 つの組に分けました。中心はトルクの罰で、最大トルクの 60 % を超えた分の 2 乗を罰します。これを外すと、3 シードとも最大トルクに達しました。重みは 31 の版で 1 つずつ変えて決め、v28 で 1 項ずつ外して学習し直す総点検をして、外しても悪くならない 9 項を外しました。報酬は学習の道具で、評価は前もって決めた指標で測っています。（Q4・Q41・Q45・Q46。全項の式は付録）");
}

// =====================================================================================================
// S6 方法 3: 起き上がりの報酬
// =====================================================================================================
{
  const s = content("本編", "方法 3/4", "起き上がりの報酬は 10 項。「胸を下に向ける → 胴体を持ち上げる → 四脚の姿勢で止まる」の順に点が入る");
  video(s, "V4_getup", M, 2.1, 5.9, 2.8, "シミュ: 次の実機の候補の検証の動画（いろいろな転び方から。普段の強さ）");
  const gx = M + 6.15, gw = CW - 6.15;
  card(s, gx, 2.1, gw, 1.5, "起き上がる（加点）", ["胴体の向き 1.0 → 胴体の高さ 2.0 → 姿勢 2.0 → 成功 3.0", "仰向けなら寝返り → 持ち上げ → 姿勢を整えて止まる"], { fill: TEAL_L });
  card(s, gx, 3.7, gw, 1.05, "ずるを防ぐ（罰）", ["接地 −1.0: 前腕と足のほかを床に着けない"], { fill: TINT });
  card(s, gx, 4.85, gw, 1.45, "機体を守り、滑らかに動く（罰）", ["トルク上限 −10（胸が床を向くまでは 85 %、そのあと 60 %）", "可動域 −5.0、立ったあとの目標角の動き −2.0、関節速度の上限 −0.5、行動の変化 −0.005"], { fill: ORANGE_L, size: 12 });
  text(s, "抜け道を、点が入る条件で先に塞いだ", { x: M, y: 5.55, w: 5.9, h: 0.35, fontSize: 14, bold: true });
  text(s, [
    { text: "高さの点は、胸が下を向いているときだけ（お尻だけ上げる、を防ぐ）", options: { bullet: { indent: 12 }, breakLine: true } },
    { text: "姿勢の点は、向きと高さがそろってから（伏せたまま関節だけ合わせる、を防ぐ）", options: { bullet: { indent: 12 }, breakLine: true } },
    { text: "成功の点は、止まっているときだけ（跳ねて高さを稼ぐ、を防ぐ）", options: { bullet: { indent: 12 } } },
  ], { x: M, y: 5.92, w: 5.9, h: 1.05, fontSize: 12, color: SUB });
  text(s, "主な重みは最初の版から変えていない。今回（v13）変えたのは報酬ではなく、比例ゲインの引き方と学習の長さ（S11）", { x: gx, y: 6.4, w: gw, h: 0.55, fontSize: 12, color: SUB });
  s.addNotes("起き上がりの報酬は 10 項です。胸を下に向けると点が入り、胸が下を向いてから高さの点、向きと高さがそろってから姿勢の点、止まっているときだけ成功の点が入ります。こうして、お尻だけ上げる、伏せたまま関節だけ合わせる、跳ねて高さを稼ぐ、といった抜け道を先に塞ぎました。トルクの罰の閾値は、寝返りの力を出せるように、胸が床を向くまでは 85 % に緩めています。主な重みは最初の版から変えておらず、今回の改善は報酬ではなく比例ゲインの引き方と学習の長さです。（Q47）");
}

// =====================================================================================================
// S7 方法 4: シード
// =====================================================================================================
{
  const s = content("本編", "方法 4/4", "同じ設定でも、乱数の種（シード）を変えると結果がばらつく。だから 3〜6 本学習して、平均とばらつきで言う");
  box(s, M, 2.08, 7.35, 1.42, TEAL_L);
  text(s, [
    { text: "シード = 学習で使う乱数の始まりの値。", options: { bold: true, breakLine: true } },
    { text: "プログラムと設定はそのままで、この値だけを 1、2、3… と変えて学習し直す。", options: { breakLine: true } },
    { text: "変わるもの: ネットワークの重みの初期値、学習中に試す行動、体ごとの個体差・指令・始めの姿勢・押し、データの並べ方", options: { color: SUB, fontSize: 12 } },
  ], { x: M + 0.2, y: 2.18, w: 6.95, h: 1.3, fontSize: 14 });
  s.addChart(pres.charts.BAR, [{ name: "前進", labels: ["シード 1", "シード 2", "シード 3"], values: [0.235, 0.229, 0.235] }], chartBase({
    x: M, y: 3.65, w: 3.55, h: 2.75, barDir: "col", chartColors: [TEAL], showValue: true, dataLabelPosition: "outEnd", dataLabelFormatCode: "0.000",
    valAxisMinVal: 0, valAxisMaxVal: 0.3, valAxisMajorUnit: 0.1, valAxisLabelFormatCode: "0.0", showLegend: false, barGapWidthPct: 60,
    title: "歩行の前進 [m/s]（3 シード）" }));
  s.addChart(pres.charts.BAR, [{ name: "成功", labels: ["1", "2", "3", "4", "5", "6"], values: [67.6, 70.6, 84.6, 81.6, 76.5, 91.9] }], chartBase({
    x: M + 3.8, y: 3.65, w: 3.55, h: 2.75, barDir: "col", chartColors: [BLUE], showValue: true, dataLabelPosition: "outEnd", dataLabelFormatCode: "0",
    valAxisMinVal: 0, valAxisMaxVal: 100, valAxisMajorUnit: 25, showLegend: false, barGapWidthPct: 50,
    title: "弱い日の仰向け [%]" }));
  text(s, "どちらもシミュ。左は歩行 3 シード（各 128 体）、右は起き上がりの次の候補の 6 シード（各 136 回）。左はばらつきが小さく、右は大きい", { x: M, y: 6.45, w: 7.35, h: 0.5, fontSize: 11, color: SUB });
  const rx = M + 7.6, rw = CW - 7.6;
  video(s, "V3_seeds", rx, 2.08, rw, rw * 9 / 16, "学習 300 回目の 3 シード（同じ設定・同じ指令）。前に歩き出したのはシード 1 だけ");
  box(s, rx, 5.35, rw, 1.6, TINT);
  text(s, [
    { text: "差が、シード間のばらつきの 2 倍（2σ）を超えたときだけ「差がある」とした（基準は結果の前に決める）", options: { bullet: { indent: 12 }, breakLine: true, paraSpaceAfter: 3 } },
    { text: "1 シードで判断すると、18 版のうち 13 版で 2σ 以上ずれた", options: { bullet: { indent: 12 } } },
  ], { x: rx + 0.18, y: 5.45, w: rw - 0.36, h: 1.45, fontSize: 12.5 });
  s.addNotes("シードは乱数の始まりの値で、プログラムと設定はそのままで、これだけを変えて学習し直します。変わるのは、ネットワークの初期値、学習中に試す行動、個体差・指令・始めの姿勢・押しの引き方などです。例えば歩行の前進は 3 シードで 0.235・0.229・0.235 とそろいますが、起き上がりの弱い日の仰向けは 67.6〜91.9 % と大きくばらつきます。右の動画は同じ設定の 3 シードを学習 300 回目で並べたもので、前に歩き出したのはシード 1 だけです。だから 3〜6 本学習して平均で言い、差は 2σ で判定しています。実機に載せたのは、そのうちの 1 本（歩行はシード 2、起き上がりの候補はシード 6）です。（Q5・Q16・Q42〜Q44）");
}

// =====================================================================================================
// S8 卒論
// =====================================================================================================
{
  const s = content("本編", "卒論", "中間提出の版は v20（61 ページ）。主張は「トルクを飽和させない歩行」と「剛性に合わせた起き上がり」の 2 つ");
  card(s, M, 2.1, 6.4, 1.95, "主張 1　歩行", ["最大トルクの小さいサーボの機体でも、トルクの飽和を報酬で抑えれば、二足歩行用の機体のまま四脚で歩く方策を学習できる", "その方策で、実機が合計 108 秒、転倒せずに歩いた"], { fill: TEAL_L, size: 13.5 });
  card(s, M, 4.2, 6.4, 1.65, "主張 2　起き上がり", ["比例ゲインの範囲を実機のサーボの剛性に合わせて学習すると、実機で起き上がれる始めの姿勢の範囲が広がった"], { fill: TEAL_L, size: 13.5 });
  const stats = [["0.233 m/s", "シミュの前進（指令 0.3、3 シード）"], ["58.1 %", "トルクの 99 % 点（最大トルク比、3 シード）"], ["108 秒", "実機で転倒なし（10/13、5 回の合計）"]];
  stats.forEach(([v, l], i) => {
    const x = M + 6.75, y = 2.1 + i * 1.27;
    text(s, v, { x, y, w: 5.35, h: 0.7, fontSize: 36, bold: true, color: TEAL });
    text(s, l, { x, y: y + 0.7, w: 5.35, h: 0.4, fontSize: 13, color: SUB });
  });
  text(s, "日程: 12/20 に実験を凍結、1〜2 月に提出。v20 では、根拠の足りない実機の右へのずれの数値を外し、測り直す予定に書き換えた（S16）。起き上がりの今回の改善（getup-v13）はまだ入っていない", { x: M, y: 6.05, w: CW, h: 0.85, fontSize: 13, color: SUB });
  s.addNotes("卒論は 12/1 に中間提出の版 v20（61 ページ）にしました。主張は 2 つです。v20 では、根拠の足りない実機の右へのずれの数値を外し、測り直す予定に書き換えました。今日の起き上がりの改善（v13）は、まだ卒論に入っていません。（Q4〜Q7）");
}

// =====================================================================================================
// S9 起き上がり: 課題
// =====================================================================================================
{
  const s = content("本編", "起き上がり 1/4", "実機では、仰向けから起き上がれない日がある。シミュでは、同じ始めの姿勢から 98.5〜100 % 起き上がる");
  card(s, M, 2.1, 5.6, 1.35, "実機 11/10（起き上がれた日）", [{ text: "3 回とも 2.3〜2.5 秒で寝返りした", options: { color: GREEN, bold: true } }], { fill: TINT });
  card(s, M, 3.6, 5.6, 1.7, "実機 11/13（起き上がれなかった日）", [{ text: "5 回とも、8 秒の中で成功の条件がそろわなかった", options: { color: RED, bold: true } }, "寝返りに 5〜7 秒かかったか、寝返りできなかった"], { fill: TINT });
  card(s, M, 5.45, 5.6, 1.45, "シミュ（今の方策、3 シード）", ["実機の仰向けの始めの姿勢 17 個 × 8 回で 98.5〜100 %", "寝返りの時間の中央値 3.2〜3.4 秒"], { fill: TEAL_L });
  const ih = 3.2, iw = ih * 640 / 360, ix = W - M - iw;
  img(s, path.join(CLIP, "S9_sim_kp7_4s.png"), ix, 2.1, iw, ih);
  text(s, "シミュ: 実機で記録した仰向けの姿勢から 4 秒後（今の方策、普段の比例ゲイン 7）。2.9 秒で寝返りした", { x: ix, y: 2.1 + ih + 0.06, w: iw, h: 0.5, fontSize: 11, color: SUB });
  box(s, ix, 6.0, iw, 0.9, ORANGE_L);
  text(s, "シミュの中で仰向けをもっと学習しても、今の物差しでは差が出ない（ほぼ 100 %）。まず、実機の失敗をシミュで再現する物差しが要る", { x: ix + 0.18, y: 6.0, w: iw - 0.36, h: 0.9, fontSize: 13, valign: "middle" });
  s.addNotes("実機では、仰向けから起き上がれない日があります。11/10 は 3 回とも 2.3〜2.5 秒で寝返りしましたが、11/13 は 5 回とも 8 秒の中で条件がそろいませんでした。シミュでは、実機で記録した同じ始めの姿勢から 98.5〜100 % 起き上がるので、シミュの中でいくら学習しても差が見えません。まず、実機の失敗をシミュで再現する物差しが要ります。（11/13 は途中で腰のヨー軸のねじの緩みを締めた日。聞かれたら Q8 の答え）");
}

// =====================================================================================================
// S10 起き上がり: 物差し
// =====================================================================================================
{
  const s = content("本編", "起き上がり 2/4", "シミュの比例ゲインを 5 に下げると、実機の失敗と同じ形になる。これを「サーボが弱い日」の物差しにした");
  s.addChart(pres.charts.BAR, [
    { name: "仰向け（実機の姿勢 17 個 × 8 回）", labels: ["4", "5", "6", "7"], values: [0, 7.8, 81.8, 99.0] },
    { name: "うつ伏せ（実機の姿勢 20 個 × 4 回）", labels: ["4", "5", "6", "7"], values: [0, 23.3, 98.4, 100] },
  ], chartBase({ x: M, y: 2.05, w: 6.7, h: 4.85, barDir: "col", barGapWidthPct: 70, chartColors: [BLUE, ORANGE],
    showValue: true, dataLabelPosition: "outEnd", dataLabelFormatCode: "0.0", valAxisMinVal: 0, valAxisMaxVal: 110, valAxisMajorUnit: 25,
    showLegend: true, legendPos: "b", title: "今の方策の成功 [%]（シミュ、3 シードの平均）", showCatAxisTitle: true, catAxisTitle: "比例ゲイン [N·m/rad]（7 が普段、学習の中心）",
    catAxisTitleFontFace: FONT, catAxisTitleFontSize: 11, catAxisTitleColor: SUB }));
  const rx = M + 7.0, rw = CW - 7.0;
  card(s, rx, 2.05, rw, 2.35, "物差し（弱い日 = 全関節を比例ゲイン 5 に）", [
    { text: "弱い日の仰向け: 実機で記録した仰向けの姿勢 17 個 × 8 回の成功", options: { color: BLUE } },
    { text: "弱い日のうつ伏せ: 同じくうつ伏せ 20 個 × 4 回", options: { color: ORANGE } },
    "どちらも 1 シードあたり。比例ゲイン 5 で寝返りに 5 秒以上かかり、8 秒の中で条件がそろわない（11/13 と同じ形）"], { fill: TINT, size: 12.5 });
  card(s, rx, 4.55, rw, 1.3, "悪くしない、の確かめ", ["普段（比例ゲイン 7）で、うつ伏せも仰向けも 95 % 以上を保つ"], { fill: TINT, size: 12.5 });
  box(s, rx, 6.0, rw, 0.9, ORANGE_L);
  text(s, "基準は結果を見る前に固定した（11/13）。全関節を一様に 5 にした模型は、実機そのものではない", { x: rx + 0.18, y: 6.0, w: rw - 0.36, h: 0.9, fontSize: 12.5, valign: "middle" });
  s.addNotes("今の方策を、比例ゲインだけ下げてシミュで動かしました。7 ではほぼ 100 %、6 で 8 割、5 で急に起き上がれなくなり、寝返りに 5 秒以上かかって 8 秒の中で条件がそろいません。これが 11/13 の実機と同じ形なので、比例ゲイン 5 を「サーボが弱い日」の物差しにしました。判定の基準は結果を見る前に固定しました。全関節を一様に 5 にした模型が実機そのものだとは言えない、という点は先に言っておきます。（Q10〜Q13）");
}

// =====================================================================================================
// S11 起き上がり: 結果
// =====================================================================================================
{
  const s = content("本編", "起き上がり 3/4", "関節ごとに硬さを変え、範囲を下げ、長く学習すると、弱い日の仰向けが 7.8 % から 78.8 % に上がった");
  const vh = CW * 504 / 1920;
  video(s, "V5_weak_day", M, 1.98, CW, vh, null);
  text(s, "下の木: 弱い日の仰向け・うつ伏せの成功（シミュ。今の方策は 3 シード、ほかは 6 シードの平均）。15 の案を 1 つずつ別の学習で試し、効いた筋だけを示す",
    { x: M, y: 1.98 + vh + 0.05, w: CW, h: 0.3, fontSize: 11, color: SUB });
  const y0 = 5.5, bh = 1.3, bw = 2.35, gap = 0.42;
  const node = (x, y, w, h, name, v1, v2, o = {}) => {
    box(s, x, y, w, h, o.fill || TINT, o.line);
    const br = o.oneLine ? "　" : null;
    text(s, [{ text: name, options: { bold: true, breakLine: true, fontSize: 13, color: o.nameColor || INK } },
      { text: "仰向け ", options: { color: BLUE, fontSize: 12 } }, { text: v1, options: { bold: true, color: BLUE, fontSize: 12, breakLine: !br } },
      { text: (br || "") + "うつ伏せ ", options: { color: ORANGE, fontSize: 12 } }, { text: v2, options: { bold: true, color: ORANGE, fontSize: 12 } }],
      { x: x + 0.12, y, w: w - 0.24, h, valign: "middle" });
  };
  node(M, y0, bw, bh, "今の方策（出発点）", "7.8 %", "23.3 %");
  arrow(s, M + bw, y0 + bh / 2, M + bw + gap, y0 + bh / 2);
  node(M + bw + gap, y0, bw, bh, "硬さを関節ごとに変える", "27.9 %", "41.9 %");
  arrow(s, M + 2 * bw + gap, y0 + bh / 2, M + 2 * bw + 2 * gap, y0 + bh / 2);
  node(M + 2 * (bw + gap), y0, bw, bh, "＋硬さの範囲を 4〜9 に", "53.9 %", "59.8 %");
  const bx2 = M + 3 * bw + 3 * gap, bw2 = CW - (3 * bw + 3 * gap), hh = (bh - 0.1) / 2;
  arrow(s, M + 3 * bw + 2 * gap, y0 + bh / 2, bx2, y0 + hh / 2);
  arrow(s, M + 3 * bw + 2 * gap, y0 + bh / 2, bx2, y0 + bh - hh / 2);
  node(bx2, y0, bw2, hh, "＋下限を 3 に", "67.9 %", "54.0 %", { oneLine: true });
  node(bx2, y0 + hh + 0.1, bw2, hh, "＋長く学習（設定は同じ）★次の候補", "78.8 %", "67.3 %", { fill: TEAL_L, line: TEAL, oneLine: true });
  s.addNotes("同じ実機の仰向けの姿勢から、左は今の方策の普段、中は今の方策の弱い日、右は次の候補の弱い日です。中は寝返りが 5 秒まで遅れ、8 秒の中で条件がそろいません。右は弱い日でも起き上がります。動画は 1 つの例で、同じ姿勢で 8 回動かすと 8/8・0/8・7/8 でした。数値は下の木で、15 の案を 1 つずつ別の学習で試し、効いたのは、硬さを関節ごとに変える、範囲を 4〜9 に下げる、の筋でした。最後の段は長く学習しただけで、設定の違いではありません。これは先に言っておきます。下限 3 と長く学習は、同じ所から分かれた別の案です。（Q14〜Q18）");
}

// =====================================================================================================
// S12 起き上がり: わかったこと
// =====================================================================================================
{
  const s = content("本編", "起き上がり 4/4", "成功は、ほぼ「比例ゲイン × ずれの上限」（出せる力）で決まる。次の候補は弱い日の仰向けで 91.9 %（シミュ）");
  text(s, "ずれの上限 = 目標角を、今の関節角から離せる幅（今は 0.08 rad）。出せる力 ≈ 比例ゲイン × ずれの上限", { x: M, y: 2.05, w: 7.4, h: 0.6, fontSize: 13.5, color: SUB });
  const hdr = (t) => ({ text: t, options: { bold: true, color: "FFFFFF", fill: { color: TEAL }, align: "center", valign: "middle" } });
  const cell = (t, o = {}) => ({ text: t, options: Object.assign({ align: "center", valign: "middle" }, o) });
  s.addTable([
    [hdr("比例ゲイン × ずれの上限"), hdr("積"), hdr("今の方策"), hdr("関節ごと＋範囲 4〜9")],
    [cell("5 × 0.08 rad"), cell("0.40"), cell("7.8 %"), cell("53.9 %")],
    [cell("4 × 0.10 rad"), cell("0.40"), cell("15.0 %"), cell("60.4 %")],
    [cell("積が 0.32 以下"), cell("—"), cell("0 %"), cell("0 %")],
  ], { x: M, y: 2.75, w: 7.4, colW: [2.5, 0.9, 1.8, 2.2], rowH: 0.5, fontFace: FONT, fontSize: 13, color: INK, border: { type: "solid", pt: 0.75, color: LINE }, fill: { color: "FFFFFF" }, lang: "ja-JP" });
  text(s, "弱い日の仰向けの成功（シミュ）。積が同じなら、ほぼ同じ成功になる", { x: M, y: 4.85, w: 7.4, h: 0.35, fontSize: 11, color: SUB });
  box(s, M, 5.35, 7.4, 1.55, TINT);
  text(s, [
    { text: "関節を 1 つだけ半分の強さ（比例ゲイン 7 → 3.5）にすると", options: { bold: true, breakLine: true } },
    { text: "関節ごと＋範囲 4〜9: どの関節でも 93 % 以上", options: { bullet: { indent: 12 }, breakLine: true } },
    { text: "今の方策: 肩のピッチを半分にすると 52〜64 %（肩に頼る動き）", options: { bullet: { indent: 12 } } },
  ], { x: M + 0.2, y: 5.45, w: 7.0, h: 1.4, fontSize: 13 });
  const rx = M + 7.75, rw = CW - 7.75;
  box(s, rx, 2.05, rw, 4.85, TEAL_L, TEAL);
  text(s, "次の実機の候補（シード 6）", { x: rx + 0.25, y: 2.2, w: rw - 0.5, h: 0.4, fontSize: 16, bold: true, color: TEAL });
  const st = [["91.9 %", "弱い日の仰向け", BLUE], ["68.8 %", "弱い日のうつ伏せ", ORANGE], ["100 %・99.3 %", "普段のうつ伏せ・仰向け", INK]];
  st.forEach(([v, l, c], i) => {
    const y = 2.75 + i * 1.08;
    text(s, v, { x: rx + 0.25, y, w: rw - 0.5, h: 0.6, fontSize: 30, bold: true, color: c });
    text(s, l, { x: rx + 0.25, y: y + 0.6, w: rw - 0.5, h: 0.35, fontSize: 12.5, color: SUB });
  });
  text(s, "偽の ESP32 での通しは済み（11/20）。実機ではまだ動かしていない", { x: rx + 0.25, y: 6.1, w: rw - 0.5, h: 0.7, fontSize: 13, bold: true, color: RED });
  s.addNotes("わかったことは、成功がほぼ「比例ゲイン × ずれの上限」、つまり出せる力で決まることです。比例ゲイン 4・ずれの上限 0.10 と、比例ゲイン 5・0.08 は、積がどちらも 0.40 で、成功もほぼ同じでした。関節ごとに硬さを変えて学習した方策は、関節を 1 つ弱くしても 93 % 以上起き上がります。今の方策は肩のピッチに頼っていました（ここは見立て）。次の実機の候補はシード 6 で、偽の ESP32 での通しは済んでいますが、実機ではまだ動かしていません。（Q19〜Q21。ずれの上限 0.10 にすればよいのでは、は Q20）");
}

// =====================================================================================================
// S13 1 つの方策: ねらい
// =====================================================================================================
const UNI = "1 つの方策（論文外）";
{
  const s = content("本編", UNI + " 1/3", "倒れたら起き上がり、そのまま指令どおり歩く方策を、1 つのネットワークで作る", GRAY);
  video(s, "V6_unified_sim", M, 2.05, 5.6, 5.6 * 544 / 960, "シミュ: 仰向けから起き上がり、そのまま前進 0.3 m/s（実機と同じシード 2）");
  const rx = M + 5.9, rw = CW - 5.9;
  text(s, "立っている度合い α（胴体の向きと高さから 0〜1）", { x: rx, y: 2.05, w: rw, h: 0.35, fontSize: 14, bold: true });
  const n = 10, sw = rw / n;
  for (let i = 0; i < n; i++) {
    const t = i / (n - 1);
    const mix = (a, b) => Math.round(a + (b - a) * t);
    const c = [[0xEA, 0x0F], [0x58, 0x76], [0x0C, 0x6E]].map(([a, b]) => mix(a, b).toString(16).padStart(2, "0")).join("").toUpperCase();
    s.addShape(pres.shapes.RECTANGLE, { x: rx + i * sw, y: 2.5, w: sw, h: 0.42, fill: { color: c }, line: { color: c } });
  }
  text(s, "α = 0　倒れている → 起き上がりの報酬", { x: rx, y: 2.98, w: rw / 2, h: 0.32, fontSize: 11.5, color: ORANGE });
  text(s, "α = 1　四脚で立っている → 歩行の報酬", { x: rx + rw / 2, y: 2.98, w: rw / 2, h: 0.32, fontSize: 11.5, color: TEAL, align: "right" });
  text(s, "α = 1 になるのは、胴体の向き u ≥ 0.966 かつ高さ ≥ 0.175 m（起き上がりの成功の条件と同じ値）", { x: rx, y: 3.35, w: rw, h: 0.5, fontSize: 11.5, color: SUB });
  card(s, rx, 3.95, rw, 2.0, "報酬の混ぜ方（S5・S6 の報酬を使う）", [
    "いつも入る: 起き上がりの高さと向き、機体を守る罰、指令の追従（α 倍）",
    "(1 − α) 倍: 起き上がりの姿勢",
    "α 倍: 残りの歩行の項"], { fill: TINT, size: 12.5 });
  box(s, rx, 6.08, rw, 0.85, ORANGE_L);
  text(s, "歩行の罰を全部 α 倍にすると、倒れたままのほうが得になり、学習が 2 回崩れた", { x: rx + 0.18, y: 6.08, w: rw - 0.36, h: 0.85, fontSize: 12.5, valign: "middle" });
  s.addNotes("ここからは論文に入れていない、興味の課題です。倒れたら起き上がり、そのまま指令どおり歩く方策を 1 つのネットワークで作りました。胴体の向きと高さから「立っている度合い α」を作り、0 なら起き上がりの報酬、1 なら歩行の報酬を使います。報酬の作りで苦労したのは、歩行の罰を全部 α 倍にすると倒れたままのほうが得になって、学習が 2 回崩れたことです。起き上がりの方策（v13）の重みから始め、歩行の指令と歩容の位相を観測に足しました。（Q25〜Q27）");
}

// =====================================================================================================
// S14 1 つの方策: シミュの結果
// =====================================================================================================
{
  const s = content("本編", UNI + " 2/3", "5 つ目の案で、先に決めた基準を満たした。ただし 2 つの方策を切り替える方式のほうが、まだすべての量で上", GRAY);
  box(s, M, 2.02, CW, 0.62, TINT);
  text(s, [{ text: "基準（11/22、結果の前に決めた）: ", options: { bold: true } }, { text: "歩行は比例ゲイン 7 で 3 シード平均 0.15 m/s 以上（切り替える方式の約 9 割）・転倒 0、普段の起き上がりはうつ伏せ・仰向けとも 95 % 以上" }],
    { x: M + 0.2, y: 2.02, w: CW - 0.4, h: 0.62, fontSize: 13, valign: "middle" });
  s.addChart(pres.charts.BAR, [{ name: "前進", labels: ["歩行だけの方策", "1 つの方策", "切り替える方式"], values: [0.114, 0.157, 0.169] }], chartBase({
    x: M, y: 2.8, w: 4.4, h: 3.55, barDir: "col", chartColors: [GRAY, TEAL, "9CA3AF"], showValue: true, dataLabelPosition: "outEnd", dataLabelFormatCode: "0.000",
    valAxisMinVal: 0, valAxisMaxVal: 0.2, valAxisMajorUnit: 0.05, valAxisLabelFormatCode: "0.00", showLegend: false, barGapWidthPct: 55,
    title: "前進 [m/s]（比例ゲイン 7）" }));
  s.addChart(pres.charts.BAR, [
    { name: "1 つの方策", labels: ["普段の\nうつ伏せ", "普段の\n仰向け", "弱い日の\n仰向け", "弱い日の\nうつ伏せ"], values: [100, 99.5, 44.9, 10.4] },
    { name: "切り替える方式", labels: ["普段の\nうつ伏せ", "普段の\n仰向け", "弱い日の\n仰向け", "弱い日の\nうつ伏せ"], values: [100, 100, 91.4, 93.7] },
  ], chartBase({ x: M + 4.6, y: 2.8, w: 7.53, h: 3.55, barDir: "col", chartColors: [TEAL, "9CA3AF"], showValue: true, dataLabelPosition: "outEnd", dataLabelFormatCode: "0.0",
    valAxisMinVal: 0, valAxisMaxVal: 110, valAxisMajorUnit: 25, showLegend: true, legendPos: "t", barGapWidthPct: 60,
    title: "起き上がりの成功 [%]" }));
  text(s, "「歩行だけの方策」は卒論の歩行（比例ゲイン 25 で学習。7 では遅くなる）。「切り替える方式」は起き上がりと歩行の 2 つの方策を α で切り替える比べる相手。どれも 3 シードの平均。案 A・B（0.142）との差 0.015 m/s は、シードのばらつき（標準偏差 0.015〜0.028）と同じくらい",
    { x: M, y: 6.42, w: CW, h: 0.55, fontSize: 11, color: SUB });
  s.addNotes("5 つ目の案で、先に決めた基準（切り替える方式の約 9 割）を満たしました。歩行は比例ゲイン 7 で 0.157 m/s、普段の起き上がりは 100 % と 99.5 % です。ただし、2 つの方策を切り替える方式のほうが、歩行も起き上がりもまだ上で、とくに弱い日の起き上がりは 44.9・10.4 % と、91.4・93.7 % の差があります。また、案 A・B との差 0.015 m/s は、シードのばらつきと同じくらいで、合否を分けたのは、いちばん遅いシードが 0.110 から 0.142 m/s に上がったことです。なお歩行だけの方策の 0.114 は、卒論の 0.233 と同じ方策を比例ゲイン 7 で動かした値です。（Q28〜Q30）");
}

// =====================================================================================================
// S15 1 つの方策: 実機
// =====================================================================================================
{
  const s = content("本編", UNI + " 3/3", "実機（11/25）で 7 回とも最後まで動き、起き上がり → 前進 → 旋回 → 押されて転んでも起き直す、までつながった", GRAY);
  const vh = 3.55, vw7a = vh * 540 / 960;
  video(s, "V7a_real_prone_walk", M, 2.05, vw7a, vh, "1 回目: うつ伏せ → 前進");
  const x2 = M + vw7a + 0.25, w2 = 6.1;
  video(s, "V7b_real_push", x2, 2.05, w2, w2 * 9 / 16, "6 回目: 押されて仰向けに倒れ、約 4 秒で起きて歩き直した");
  const rx = x2 + w2 + 0.25, rw = W - M - rx;
  const st = [["5/5 回", "うつ伏せから四脚へ（1.4〜3.6 秒）", GREEN], ["2/2 回", "仰向けから。ただし 12.3・13.2 秒（シミュは中央値 3.2 秒）", ORANGE], ["173.6°", "左旋回 0.5 rad/s × 6 秒（指令の約 101 %、ジャイロ）", INK]];
  st.forEach(([v, l, c], i) => {
    const y = 2.05 + i * 1.32;
    text(s, v, { x: rx, y, w: rw, h: 0.55, fontSize: 26, bold: true, color: c });
    text(s, l, { x: rx, y: y + 0.55, w: rw, h: 0.7, fontSize: 12, color: SUB });
  });
  box(s, M, 6.22, CW, 0.72, TINT);
  text(s, "歩いた距離は測っていない。仰向けの遅さは、実機の姿勢をシミュに置くと出ない → 始めの姿勢ではなく、実機とシミュの差（候補: 電源のコード・床・サーボ・IMU。確かめていない、付録）",
    { x: M + 0.2, y: 6.22, w: CW - 0.4, h: 0.72, fontSize: 12.5, valign: "middle" });
  s.addNotes("11/25 に実機で 7 回動かし、7 回とも最後まで動きました。うつ伏せからは 5 回とも数秒で四脚になり、前進・左旋回もできました。押されて転んでも、自分で起き上がって歩き直しました。弱いところは、仰向けから 12〜13 秒かかったことで、実機の姿勢をシミュに置くと速く起きるので、始めの姿勢ではなく実機とシミュの差です。IMU のずれの話は見立てで、確かめていません。歩いた距離は測っていません。（Q31〜Q35）");
}

// =====================================================================================================
// S16 今後と相談
// =====================================================================================================
{
  const s = content("本編", "今後と相談", "今後は、起き上がりの次の候補と、歩行の測り直しを実機で行う。相談したいことが 5 つ");
  card(s, M, 2.05, 5.0, 3.6, "今後（12/20 に実験を凍結）", [
    "起き上がりの次の候補を実機で。今の方策と、同じ置き方の仰向け・うつ伏せで並べる",
    "歩行の測り直し: カメラとマーカーで 6 方向 × 5 回。シミュの比例ゲイン 25・15・10・7 と並べる（実機の時間 30〜40 分）",
    "1〜2 月に提出"], { fill: TEAL_L, size: 13.5 });
  const qs = ["1 つの方策を卒論に入れるか（案: 今後の課題の節に 1〜2 ページ）", "実機の時間（歩行の測り直しと、起き上がりの次の候補。同じ日なら歩行を先に）",
    "起き上がりの今回の改善を卒論に入れる条件（実機で確かめてから 10 章に足すか）", "実機で、ずれの上限 0.10 rad を試してよいか", "共用の機体のファームの運用（使うたびに控えを取り、書き込みと書き戻しが要る）"];
  const rx = M + 5.3, rw = CW - 5.3;
  text(s, "相談", { x: rx, y: 2.05, w: rw, h: 0.4, fontSize: 16, bold: true, color: TEAL });
  qs.forEach((q, i) => {
    const y = 2.55 + i * 0.86;
    s.addShape(pres.shapes.OVAL, { x: rx, y: y + 0.05, w: 0.48, h: 0.48, fill: { color: TEAL }, line: { color: TEAL } });
    text(s, String(i + 1), { x: rx, y: y + 0.05, w: 0.48, h: 0.48, fontSize: 15, bold: true, color: "FFFFFF", align: "center", valign: "middle" });
    text(s, q, { x: rx + 0.65, y, w: rw - 0.65, h: 0.75, fontSize: 14, valign: "middle" });
  });
  s.addNotes("今後は、起き上がりの次の候補と、歩行の測り直しを実機で行います。相談したいことは 5 つです。1 つの方策を卒論に入れるか、実機の時間、起き上がりの改善を卒論に入れる条件、ずれの上限 0.10 を実機で試してよいか、共用の機体のファームの運用です。");
}

// =====================================================================================================
// 付録
// =====================================================================================================
pres.addSection({ title: "付録" });
{
  const s = pres.addSlide({ masterName: "DARK", sectionTitle: "付録" });
  text(s, "付録", { x: M, y: 2.6, w: CW, h: 1.0, fontSize: 40, bold: true, color: "FFFFFF" });
  text(s, "質問が来たら出す。A1 用語、A2 成功の条件、A3 比例ゲインの掃引、A4 シードのばらつき、A5 比例ゲインを変えたときの歩行、A6 実機とシミュの切り分け、A7 歩行の測り直し、A8 実機 7 回の記録", { x: M, y: 3.7, w: 9.5, h: 1.2, fontSize: 15, color: "C9D3D1" });
}
const tableOpts = (o) => Object.assign({ x: M, y: 2.05, w: CW, fontFace: FONT, fontSize: 13, color: INK, border: { type: "solid", pt: 0.75, color: LINE }, fill: { color: "FFFFFF" }, rowH: 0.42, valign: "middle", lang: "ja-JP" }, o);
const H = (t) => ({ text: t, options: { bold: true, color: "FFFFFF", fill: { color: TEAL } } });
{
  const s = content("付録", "A1", "用語と記号");
  const rows = [["方策", "観測から 22 関節の目標角を出すニューラルネットワーク"], ["報酬", "動きの良し悪しを点にしたもの。毎周期、項 × 重み × 0.02 s を足す"],
    ["イテレーション", "4096 体を 24 周期動かし、PPO で方策を直す 1 回"], ["シード", "学習で使う乱数の始まりの値。設定はそのままで、これだけ変えて学習し直す"],
    ["比例ゲイン", "シミュの PD 制御で、ずれ 1 rad あたりに出すトルク [N·m/rad]。実機のサーボの硬さは「剛性」と呼ぶ"],
    ["ずれの上限", "目標角を、今の関節角から離せる幅（起き上がりは 0.08 rad）"], ["弱い日の仰向け・うつ伏せ", "実機の始めの姿勢を、全関節を比例ゲイン 5 にしたシミュで動かした成功（17 個 × 8 回、20 個 × 4 回）"],
    ["普段のうつ伏せ・仰向け", "比例ゲイン 7 での成功（悪くしない、の確かめ）"], ["u（胴体の向き）", "重力の向きの成分。四脚・うつ伏せで +1、横向き 0、仰向け −1"],
    ["α（立っている度合い）", "clip((u − 0.90) / 0.066) × clip((h − 0.12) / 0.055)。h は胴体の高さ"], ["2σ の判定", "差がシード間の標準偏差の 2 倍を超えたときだけ「差がある」とする"]];
  s.addTable([[H("言葉"), H("意味")], ...rows], tableOpts({ colW: [2.9, CW - 2.9], fontSize: 12, rowH: 0.38 }));
}
{
  const s = content("付録", "A2", "起き上がりの成功の条件: 次の 5 つが 1 秒続くこと（8 秒の中で）。シミュと実機で同じ定義");
  const rows = [["胴体の向き", "u > 0.966（四脚の向きから 15° 以内）"], ["関節", "全関節が四脚の公称姿勢から 0.3 rad 以内"], ["胴体の高さ", "0.175 m 以上"],
    ["接地", "手足の先のほかが床に触れていない（実機では測れないので除く）"], ["角速度", "胴体の角速度 0.5 rad/s 未満"]];
  s.addTable([[H("条件"), H("値")], ...rows], tableOpts({ colW: [3.0, CW - 3.0], rowH: 0.55, fontSize: 14 }));
  text(s, "実機では接地を除いた 4 つで判定する。胴体の高さは、関節角と重力の向きから推定する。出典: docs/CodeGuide/05_getup.md、卒論 10 章", { x: M, y: 5.6, w: CW, h: 0.6, fontSize: 12, color: SUB });
}
{
  const s = content("付録", "A3", "比例ゲインの掃引（今の方策、シミュ、3 シードの範囲）: 6 と 5 のあいだで急に起き上がれなくなる");
  s.addTable([[H("比例ゲイン"), H("実機の仰向け 17 姿勢 × 8 の成功"), H("寝返りの時間の中央値"), H("うつ伏せ 20 姿勢 × 4 の成功")],
    ["7（学習の中心）", "98.5〜100 %", "3.2〜3.4 s", "100 %"], ["6", "73.5〜86.0 %", "3.9〜4.0 s", "97.5〜98.8 %"],
    ["5", "2.9〜12.5 %", "5.1〜5.4 s（寝返りに届いたのは 85〜98 %）", "12.5〜36.2 %"], ["4", "0 %", "7.1〜7.3 s（届いたのは 15〜44 %）", "0 %"], ["3", "0 %", "届かない", "0 %"]],
    tableOpts({ colW: [2.2, 3.2, 3.6, CW - 9.0], rowH: 0.55 }));
  text(s, "出典: experiments/getup/v13_plan.md §1.1（eval/v13/kpsweep_getup12-real-s*.json）", { x: M, y: 5.6, w: CW, h: 0.4, fontSize: 11, color: SUB });
}
{
  const s = content("付録", "A4", "シード間のばらつき（v23 を 4 シード）。版の差は、この 2σ を超えたときだけ「差がある」とした");
  s.addTable([[H("指標"), H("v23 の平均"), H("σ"), H("2σ"), H("18 版をプールした σ"), H("倍率")],
    ["トルクの平均 [%]", "18.12", "0.27", "0.55", "0.53", "1.9"], ["トルクの 99 % 点 [%]", "60.48", "0.85", "1.71", "2.00", "2.3"],
    ["前進速度 [m/s]", "0.2357", "0.0047", "0.0093", "0.0094", "2.0"], ["横方向ドリフト率 [%]", "9.03", "2.22", "4.43", "2.95", "1.3"],
    ["膝の可動範囲 [°]", "33.05", "5.74", "11.48", "7.19", "1.3"], ["着地の足裏の傾き [°]", "3.90", "0.50", "0.99", "1.95", "3.9"],
    ["接地の左右差 [pt]", "4.40", "0.56", "1.12", "2.87", "5.1"], ["歩容の一致率 [%]", "86.21", "1.07", "2.13", "1.35", "1.3"]],
    tableOpts({ colW: [3.4, 1.7, 1.5, 1.5, 2.4, CW - 10.5], rowH: 0.45 }));
  text(s, "標準偏差は n − 1 で割る。倍率 = プールした σ ÷ v23 の σ。出典: 卒論 6.3 節の表 tab:noise", { x: M, y: 6.35, w: CW, h: 0.4, fontSize: 11, color: SUB });
}
{
  const s = content("付録", "A5", "比例ゲインを変えたときの歩行（学習し直さない、3 シードの平均）。比例ゲイン 7 では前進が 49 % に下がる");
  s.addTable([[H("比例ゲイン"), H("前進 [m/s] v31"), H("前進 トルクの罰なし"), H("保持率 v31"), H("保持率 罰なし"), H("99 % 点 v31"), H("99 % 点 罰なし")],
    ["25（学習）", "0.233", "0.274", "100 %", "100 %", "58.1 %", "100 %"], ["15", "0.204", "0.254", "87.6 %", "92.8 %", "37.6 %", "100 %"],
    ["10", "0.162", "0.221", "69.5 %", "80.4 %", "34.8 %", "100 %"], ["7", "0.114", "0.178", "49.0 %", "65.1 %", "34.4 %", "100 %"]],
    tableOpts({ colW: [1.8, 1.8, 2.1, 1.6, 1.7, 1.5, CW - 10.5], rowH: 0.55 }));
  text(s, "S14 の「歩行だけの方策 0.114」は、卒論の 0.233 と同じ方策を比例ゲイン 7 で動かした値。出典: 卒論 8.5 節の表 tab:kprobust", { x: M, y: 5.2, w: CW, h: 0.5, fontSize: 12, color: SUB });
}
{
  const s = content("付録", "A6", "実機の姿勢をシミュに置くと、どの姿勢からも速く立ち直る。仰向けの遅さは、始めの姿勢ではなく実機とシミュの差", GRAY);
  img(s, path.join(FIG, "fig2_real_pose_sim.png"), M, 1.98, 6.3, 6.3 * 1647 / 2148);
  text(s, [
    { text: "置いた仰向け: シミュは 4.6・4.1 秒、実機は 13.7・14.0 秒", options: { bullet: { indent: 12 }, breakLine: true, paraSpaceAfter: 4 } },
    { text: "押されて仰向け: シミュ 3.0〜3.9 秒、実機 3.5〜4.0 秒（ほぼ同じ）", options: { bullet: { indent: 12 }, breakLine: true, paraSpaceAfter: 4 } },
    { text: "比例ゲイン 5 にしても、置いた仰向けだけが遅いことは説明できない", options: { bullet: { indent: 12 }, breakLine: true, paraSpaceAfter: 4 } },
    { text: "候補: 電源のコード（止まっている間、体のすぐ横にあった）、床、サーボ、IMU", options: { bullet: { indent: 12 }, breakLine: true, paraSpaceAfter: 4 } },
    { text: "IMU のずれ（7 回目の終わりに 23.7°）は見立てで、シミュでは止まりを再現しなかった", options: { bullet: { indent: 12 } } },
  ], { x: M + 6.7, y: 2.1, w: CW - 6.7, h: 4.6, fontSize: 13 });
}
{
  const s = content("付録", "A7", "歩行の測り直し: カメラとマーカーで 6 方向 × 5 回、同じ条件で測る（卒論 9.4 節を置き換える）");
  card(s, M, 2.05, 5.9, 2.2, "なぜ", ["11/10 は、メジャーから離して歩かせ、距離を目視で読んだ", "向きは外部から測っていない（右へ斜めに進む傾向の量を出せない）"], { fill: TINT });
  card(s, M + 6.2, 2.05, CW - 6.2, 2.2, "方法", ["スマホを三脚で固定し、機体の背中と床にマーカーを貼る", "合成画像での誤差: 進んだ距離 0.3 mm、横 0.7 mm、向き 0.18°"], { fill: TINT });
  card(s, M, 4.45, CW, 1.6, "比べる相手（シミュ）", ["同じ指令の列を、比例ゲイン 25・15・10・7 で動かした 24 本。前進 0.3 m/s を 7 秒で 1.57・1.42・1.07・0.69 m", "状態: 準備は済み、まだ測っていない。実機の時間 30〜40 分"], { fill: TEAL_L });
}
{
  const s = content("付録", "A8", "1 つの方策の実機 11/25 の記録（胴体の向き u と四脚の区間、1〜6 回目）", GRAY);
  const h = 4.95, w = h * 2139 / 2211;
  img(s, path.join(FIG, "fig1_real_unified_trials_1to6.png"), M, 1.98, w, h);
  text(s, [
    { text: "7 回とも最後まで動いた（自動の中止なし）", options: { bullet: { indent: 12 }, breakLine: true, paraSpaceAfter: 4 } },
    { text: "うつ伏せから 5 回とも、1.4〜3.6 秒で四脚へ", options: { bullet: { indent: 12 }, breakLine: true, paraSpaceAfter: 4 } },
    { text: "2・3 回目（仰向け）: 4〜5 秒で横向きまで寝返り、上になった腕を伸ばしたまま約 5 秒止まった。そのあとうつ伏せへ倒れ込んで四脚に（動画）", options: { bullet: { indent: 12 }, breakLine: true, paraSpaceAfter: 4 } },
    { text: "止まっている間、電源のコードが体のすぐ横にあった", options: { bullet: { indent: 12 }, breakLine: true, paraSpaceAfter: 4 } },
    { text: "7 回目（図にない）: 強く押して倒したあと、前が持ち上がった形（u 0.40）で約 14 秒止まり、最後まで戻らなかった", options: { bullet: { indent: 12 }, breakLine: true, paraSpaceAfter: 4 } },
    { text: "出典: experiments/real/20261125_unified/README.md", options: { color: SUB, fontSize: 11 } },
  ], { x: M + w + 0.4, y: 2.1, w: CW - w - 0.4, h: 4.6, fontSize: 13 });
}

// ZIP の中のフォルダーの項目を除く（クラウドのサービスで開けなくなることがある、validate.py の注意）
const JSZip = require("jszip");
pres.writeFile({ fileName: OUT })
  .then(() => JSZip.loadAsync(fs.readFileSync(OUT)))
  .then(async (zip) => {
    // remove() はフォルダーの中身ごと消すので、ファイルの項目だけを新しい ZIP へ写す
    const out = new JSZip();
    for (const k of Object.keys(zip.files)) {
      if (zip.files[k].dir) continue;
      out.file(k, await zip.files[k].async("nodebuffer"), { createFolders: false });
    }
    return out.generateAsync({ type: "nodebuffer", compression: "DEFLATE" });
  })
  .then((buf) => { fs.writeFileSync(OUT, buf); console.log("→", OUT); });
