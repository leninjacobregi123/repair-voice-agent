// Cases the latest run sent to a human, urgent ones first. Usage: mongosh <url>/repair db/human_cases.js
const latest = db.human_queue.find().sort({ created_at: -1 }).limit(1).next();
db.human_queue.find(
  { status: "open", run_id: latest.run_id },
  { _id: 0, visit_id: 1, customer: 1, priority: 1, reason: 1 }
).sort({ priority: 1, visit_id: 1 }).forEach(d => printjson(d));
