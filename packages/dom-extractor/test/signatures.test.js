import assert from "node:assert/strict";
import test from "node:test";
import { extract } from "../dist/index.js";

const cases = [
  ["城市道路规划", "<p>记者：韩云 周晓</p>", ["韩云", "周晓"]],
  ["最新城市动态", "<p>本月15日电（记者江明、张晓）新的报告发布。</p>", ["江明", "张晓"]],
  ["都市の交通計画", "<header><p>著者：佐藤花子<br>ブログを見る</p></header>", ["佐藤花子"]],
  ["地域の住宅整備", "<p>（横田宏明記者報告）</p>", ["横田宏明"]],
  ["지역 보도 자료", "<p>박하늘 기자 writer@example.org</p>", ["박하늘"]],
  ["도시의 교통 정책", "<p>[서울=통신] 김시영 기자 = 오늘 계획을 발표했다.</p>", ["김시영"]],
  ["道路更新情况", "<p>来源：城市日报</p><p>责任编辑：张晓</p>", []],
  ["公共交通の整備", "<p>記者会見</p>", []],
  ["交通计划调整", "<aside><p>作者：吴青</p></aside><p>记者表示</p>", []],
  ["最新综合报道", "<p>通讯社记者：据报道，周一有新消息。</p>", []],
  ["現代の都市計画", "<p>著者：山田 太郎</p>", ["山田 太郎"]],
  ["대중교통 이용 현황", '<p>기자<a href="/journalist/100">정민아</a></p><p>정민아 기자 writer@example.org</p>', ["정민아"]],
  ["最新交通計畫", '<p>地方報／ 記者<a href="/news/reporter/abc">陳明智</a>、<a href="/news/reporter/efg">周曉華</a>／報導</p>', ["陳明智", "周曉華"]],
];

for (const [title, line, expected] of cases) {
  test("byline evidence in " + title, async () => {
    const prose = "<p>" + "地域のために新しい住宅と道路を作る計画が発表されました。新しい取り組みが進んでいます。".repeat(9) + "</p>";
    const html = `<title>${title}</title><main><article><h1>${title}</h1>${line}${prose}</article></main>`;
    for (const format of ["text","markdown"]) {
      const r = await extract(html, {formats:[format]});
      assert.deepEqual(r.authors, expected);
      assert.equal(r.authorConfidences.length, r.authors.length);
    }
  });
}
