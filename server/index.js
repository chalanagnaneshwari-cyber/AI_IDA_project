import express from "express";
import cors from "cors";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { runBridge } from "./bridge.js";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const PROJECT_ROOT = path.resolve(__dirname, "..");
const PORT = process.env.PORT || 5000;

const app = express();
app.use(cors());
app.use(express.json({ limit: "1mb" }));

function asyncHandler(fn) {
  return (req, res) => fn(req, res).catch((e) => {
    console.error(e);
    res.status(400).json({ ok: false, error: e.message, details: e.details || null });
  });
}

app.get("/api/health", asyncHandler(async (_req, res) => {
  const data = await runBridge("health");
  res.json({ ok: true, data });
}));

app.get("/api/scenarios", asyncHandler(async (_req, res) => {
  res.json({ ok: true, data: await runBridge("scenarios") });
}));

app.get("/api/vehicles", asyncHandler(async (_req, res) => {
  res.json({ ok: true, data: await runBridge("vehicles.list") });
}));

app.post("/api/auth/register", asyncHandler(async (req, res) => {
  res.json({ ok: true, data: await runBridge("auth.register", req.body || {}) });
}));
app.post("/api/auth/login", asyncHandler(async (req, res) => {
  res.json({ ok: true, data: await runBridge("auth.login", req.body || {}) });
}));
app.post("/api/auth/recover-username", asyncHandler(async (req, res) => {
  res.json({ ok: true, data: await runBridge("auth.recover_username", req.body || {}) });
}));
app.post("/api/auth/reset-password", asyncHandler(async (req, res) => {
  res.json({ ok: true, data: await runBridge("auth.reset_password", req.body || {}) });
}));

// Simulation / real OBD
app.post("/api/sim/read", asyncHandler(async (req, res) => {
  res.json({ ok: true, data: await runBridge("sim.read", req.body || {}) });
}));
app.post("/api/sim/reset", asyncHandler(async (req, res) => {
  res.json({ ok: true, data: await runBridge("sim.reset", req.body || {}) });
}));
app.get("/api/obd/status", asyncHandler(async (_req, res) => {
  res.json({ ok: true, data: await runBridge("obd.status") });
}));
app.post("/api/obd/connect", asyncHandler(async (req, res) => {
  res.json({ ok: true, data: await runBridge("obd.connect", req.body || {}) });
}));
app.post("/api/obd/disconnect", asyncHandler(async (_req, res) => {
  res.json({ ok: true, data: await runBridge("obd.disconnect") });
}));
app.post("/api/obd/read", asyncHandler(async (req, res) => {
  res.json({ ok: true, data: await runBridge("obd.read", req.body || {}) });
}));

// Analysis / diagnosis
app.post("/api/analyze", asyncHandler(async (req, res) => {
  res.json({ ok: true, data: await runBridge("analyze", req.body || {}) });
}));
app.post("/api/diagnose-symptoms", asyncHandler(async (req, res) => {
  res.json({ ok: true, data: await runBridge("diagnose_symptoms", req.body || {}) });
}));

// History
app.get("/api/history/readings", asyncHandler(async (req, res) => {
  res.json({ ok: true, data: await runBridge("history.readings", { limit: Number(req.query.limit || 200) }) });
}));
app.get("/api/history/predictions", asyncHandler(async (req, res) => {
  res.json({ ok: true, data: await runBridge("history.predictions", { limit: Number(req.query.limit || 200) }) });
}));
app.get("/api/history/diagnoses", asyncHandler(async (req, res) => {
  res.json({ ok: true, data: await runBridge("history.diagnoses", { limit: Number(req.query.limit || 200) }) });
}));
app.get("/api/history/sessions", asyncHandler(async (req, res) => {
  res.json({ ok: true, data: await runBridge("history.sessions", { limit: Number(req.query.limit || 100) }) });
}));

// Alerts
app.get("/api/alerts/active", asyncHandler(async (_req, res) => {
  res.json({ ok: true, data: await runBridge("alerts.active") });
}));
app.get("/api/alerts", asyncHandler(async (req, res) => {
  res.json({ ok: true, data: await runBridge("alerts.all", { limit: Number(req.query.limit || 300) }) });
}));
app.post("/api/alerts/:id/ack", asyncHandler(async (req, res) => {
  res.json({ ok: true, data: await runBridge("alerts.ack", { id: Number(req.params.id) }) });
}));
app.post("/api/alerts/ack-all", asyncHandler(async (_req, res) => {
  res.json({ ok: true, data: await runBridge("alerts.ack_all") });
}));

// Admin
app.get("/api/admin/stats", asyncHandler(async (_req, res) => {
  res.json({ ok: true, data: await runBridge("stats") });
}));
app.get("/api/admin/users", asyncHandler(async (_req, res) => {
  res.json({ ok: true, data: await runBridge("users.list") });
}));
app.delete("/api/admin/users/:id", asyncHandler(async (req, res) => {
  res.json({ ok: true, data: await runBridge("users.delete", { user_id: Number(req.params.id) }) });
}));

// Serve built client in production
const dist = path.join(PROJECT_ROOT, "client", "dist");
app.use(express.static(dist));
app.get("*", (req, res, next) => {
  if (req.path.startsWith("/api/")) return next();
  res.sendFile(path.join(dist, "index.html"), (err) => {
    if (err) res.status(200).send("ECBS API running. Build the client to serve the UI.");
  });
});

app.listen(PORT, () => {
  console.log(`ECBS server running on http://localhost:${PORT}`);
});
