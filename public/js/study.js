// The study maths. No page code in here, so it can be tested on its own.

export const INTERVALS = [1, 3, 7, 16]; // days before a mistake comes back

export function dayKey(date = new Date()) {
  const two = (n) => String(n).padStart(2, "0");
  return `${date.getFullYear()}-${two(date.getMonth() + 1)}-${two(date.getDate())}`;
}

const utc = (key) => Date.UTC(...key.split("-").map((n, i) => (i === 1 ? n - 1 : +n)));
export const daysBetween = (from, to) => Math.round((utc(to) - utc(from)) / 86400000);
export const addDays = (key, n) => new Date(utc(key) + n * 86400000).toISOString().slice(0, 10);

// Bayesian estimate: start from "no idea" (50%) and let each answer move it.
// It is the mean of a Beta(1 + right, 1 + wrong) distribution.
export function mastery(attempts, topic, course) {
  const mine = attempts.filter((a) => a.topic === topic && a.course === course);
  return (mine.filter((a) => a.correct).length + 1) / (mine.length + 2);
}

// Wrong: into the mistake book, back tomorrow. Right when it was due: wait
// longer next time, and leave the book after the last interval.
export function recordAnswer(state, question, picked, today) {
  const correct = picked === question.answer;
  state.attempts.push({ id: question.id, topic: question.topic, course: question.course, correct, day: today });
  const entry = state.mistakes[question.id];
  if (!correct) {
    state.mistakes[question.id] = { step: 0, due: addDays(today, INTERVALS[0]), picked };
  } else if (entry && entry.due <= today) {
    entry.step += 1;
    if (entry.step >= INTERVALS.length) delete state.mistakes[question.id];
    else entry.due = addDays(today, INTERVALS[entry.step]);
  }
  return correct;
}

export const dueMistakes = (state, today) =>
  Object.keys(state.mistakes)
    .filter((id) => state.mistakes[id].due <= today)
    .sort((a, b) => state.mistakes[a].due.localeCompare(state.mistakes[b].due));

// One entry per day until the exam. Weakest untouched topics come first, then
// weak topics repeat more often than strong ones. The end is kept for review.
export function buildPlan({ topics, studied = {}, today, examDate }) {
  const days = daysBetween(today, examDate);
  if (days <= 0 || !topics.length) return [];
  const reviewDays = days >= 7 ? 2 : days >= 2 ? 1 : 0;
  const studyDays = days - reviewDays;
  const times = Object.fromEntries(topics.map((t) => [t.name, studied[t.name] || 0]));
  const plan = [];
  for (let d = 0; d < studyDays; d++) {
    const untouched = topics.filter((t) => !times[t.name]).length;
    const perDay = Math.max(1, Math.ceil(untouched / (studyDays - d)));
    const priority = (t) => (times[t.name] ? 0 : 10) + (1 - t.mastery) / (1 + times[t.name]);
    const chosen = [...topics].sort((a, b) => priority(b) - priority(a)).slice(0, perDay);
    chosen.forEach((t) => (times[t.name] += 1));
    plan.push({ date: addDays(today, d), kind: "study", topics: chosen.map((t) => t.name) });
  }
  for (let d = studyDays; d < days; d++) plan.push({ date: addDays(today, d), kind: "review", topics: [] });
  return plan;
}

// Weakest topic first, then the question answered least often.
export function nextQuestion(questions, attempts, avoid) {
  const seen = (q) => attempts.filter((a) => a.id === q.id).length;
  const pool = questions.length > 1 ? questions.filter((q) => q.id !== avoid) : questions;
  return [...pool].sort((a, b) =>
    seen(a) - seen(b) || mastery(attempts, a.topic, a.course) - mastery(attempts, b.topic, b.course))[0];
}
