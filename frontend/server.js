// Serveur Node.js de production : sert le tableau de bord compilé (dist/) et relaie /api vers FastAPI.
// Usage : npm run build && npm start   (variables : PORT=3000, API_URL=http://localhost:8000)
import express from "express";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { createProxyMiddleware } from "http-proxy-middleware";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const app = express();
const PORT = process.env.PORT || 3000;
const API_URL = process.env.API_URL || "http://localhost:8000";

app.use("/api", createProxyMiddleware({ target: `${API_URL}/api`, changeOrigin: true, proxyTimeout: 120000 }));
app.use(express.static(path.join(__dirname, "dist")));
app.get("*", (_req, res) => res.sendFile(path.join(__dirname, "dist", "index.html")));

app.listen(PORT, () => console.log(`AeroNav : http://localhost:${PORT}  (API : ${API_URL})`));
