import assert from "node:assert/strict";
import test from "node:test";
import { addDays, buildPlan, daysBetween, dueMistakes, mastery, nextQuestion, recordAnswer } from "../public/js/study.js";

const q = { id: "q1", topic: "T", course: "C", answer: 2 };
const fresh = () => ({ attempts: [], mistakes: {} });

test("dates cross months, years and leap days", () => {
  assert.equal(addDays("2026-12-31", 1), "2027-01-01");
  assert.equal(daysBetween("2028-02-28", "2028-03-01"), 2);
});

test("mastery starts at a half and moves with answers", () => {
  assert.equal(mastery([], "T", "C"), 0.5);
  const right = { topic: "T", course: "C", correct: true };
  assert.equal(mastery([right, right], "T", "C"), 0.75);
  assert.equal(mastery([right], "T", "OTHER"), 0.5);
});

test("a mistake returns after 1, 3, 7 and 16 days, then leaves", () => {
  const s = fresh(); let day = "2026-12-27";
  recordAnswer(s, q, 0, day);
  for (const wait of [1, 3, 7, 16]) {
    assert.deepEqual(dueMistakes(s, addDays(day, wait - 1)), []);
    day = addDays(day, wait);
    assert.deepEqual(dueMistakes(s, day), ["q1"]);
    recordAnswer(s, q, 2, day);
  }
  assert.deepEqual(s.mistakes, {});
});

test("getting it right early doesn't skip ahead, and wrong again starts over", () => {
  const s = fresh();
  recordAnswer(s, q, 0, "2026-12-27"); recordAnswer(s, q, 2, "2026-12-27");
  assert.equal(s.mistakes.q1.due, "2026-12-28");
  recordAnswer(s, q, 2, "2026-12-28"); recordAnswer(s, q, 1, "2026-12-29");
  assert.deepEqual([s.mistakes.q1.step, s.mistakes.q1.due], [0, "2026-12-30"]);
});

const topics = [{ name: "strong", mastery: 0.9 }, { name: "weak", mastery: 0.2 }, { name: "ok", mastery: 0.6 }];
const count = (plan, name) => plan.filter((d) => d.topics.includes(name)).length;

test("the plan covers everything, favours weak topics and ends in review", () => {
  const plan = buildPlan({ topics, today: "2026-12-27", examDate: "2027-01-10" });
  assert.equal(plan.length, 14);
  assert.deepEqual(plan.slice(0, 3).map((d) => d.topics[0]), ["weak", "ok", "strong"]);
  assert.ok(count(plan, "weak") > count(plan, "strong"));
  assert.deepEqual(plan.slice(-2).map((d) => d.kind), ["review", "review"]);
});

test("a short plan still covers everything", () => {
  for (const date of ["2026-12-28", "2026-12-29", "2026-12-30"]) {
    const plan = buildPlan({ topics, today: "2026-12-27", examDate: date });
    for (const t of topics) assert.ok(count(plan, t.name) >= 1, date + t.name);
  }
  assert.deepEqual(buildPlan({ topics, today: "2026-12-27", examDate: "2026-12-27" }), []);
});

test("finished topics move down the list", () => {
  const plan = buildPlan({ topics, studied: { weak: 1 }, today: "2026-12-27", examDate: "2027-01-10" });
  assert.equal(plan[0].topics[0], "ok");
});

test("practice doesn't repeat the last question", () => {
  const two = [q, { ...q, id: "q2" }];
  assert.equal(nextQuestion(two, [], "q1").id, "q2");
  assert.equal(nextQuestion([q], [], "q1").id, "q1");
});
