import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  Search, Maximize2, Minimize2, Plus, Minus, RotateCcw, Download, Sparkles,
  Tag, Compass, GitBranch, Crosshair, Expand, Eye, EyeOff, Waypoints,
} from "lucide-react";
import { api } from "../lib/api";
import { n0 } from "../lib/format";

const LABEL_COLORS = {
  Route: "#22c55e",
  Leg: "#38bdf8",
  Aircraft: "#3b82f6",
  Airport: "#eab308",
  Regulation: "#f43f5e",
  Constraint: "#fb923c",
  Airspace: "#a855f7",
  WeatherZone: "#ec4899",
  WeatherScenario: "#14b8a6",
  Waypoint: "#64748b",
};

const nodeColor = (lbl) => LABEL_COLORS[lbl] || "#60a5fa";

function hexRgba(hex, a) {
  const h = hex.replace("#", "");
  const n = parseInt(h, 16);
  return `rgba(${(n >> 16) & 255},${(n >> 8) & 255},${n & 255},${a})`;
}

// Calcule la distance d'un point à une courbe quadratique (pour cliquer sur les arêtes)
function distToQuad(px, py, x1, y1, cx, cy, x2, y2) {
  let minD = Infinity;
  for (let i = 0; i <= 12; i++) {
    const t = i / 12, mt = 1 - t;
    const x = mt * mt * x1 + 2 * mt * t * cx + t * t * x2;
    const y = mt * mt * y1 + 2 * mt * t * cy + t * t * y2;
    const d = Math.hypot(px - x, py - y);
    if (d < minD) minD = d;
  }
  return minD;
}

export default function BloomGraph() {
  const [presets, setPresets] = useState([]);
  const [graph, setGraph] = useState({ center: null, nodes: [], edges: [], stats: {} });
  const [loading, setLoading] = useState(true);
  const [expanding, setExpanding] = useState(false);
  const [error, setError] = useState(null);

  const [depth, setDepth] = useState(2);
  const [includeWp, setIncludeWp] = useState(false);
  const [showLinkLabels, setShowLinkLabels] = useState(true);
  const [layoutMode, setLayoutMode] = useState("force"); // force | radial | cluster
  const [hiddenLabels, setHiddenLabels] = useState(() => new Set());
  const [fullscreen, setFullscreen] = useState(false);

  const [selectedNodeId, setSelectedNodeId] = useState(null);
  const [selectedEdgeId, setSelectedEdgeId] = useState(null);
  const [hovered, setHovered] = useState({ type: null, id: null });

  const [searchText, setSearchText] = useState("");
  const [searchResults, setSearchResults] = useState([]);
  const [searchOpen, setSearchOpen] = useState(false);

  const [zoomPct, setZoomPct] = useState(100);

  // État mutable pour la simulation physique 60 fps sans re-rendu React à chaque frame
  const canvasRef = useRef(null);
  const wrapRef = useRef(null);
  const renderStateRef = useRef({});
  const simRef = useRef({
    nodes: [],
    edges: [],
    pos: new Map(), // id -> { x, y, vx, vy, fx, fy }
    cam: { x: 0, y: 0, scale: 0.9 },
    dragNode: null,
    panStart: null,
    moved: false,
    alpha: 1,
    size: { w: 800, h: 560 },
  });

  const loadExplore = useCallback(async (opts = {}) => {
    setLoading(true);
    setError(null);
    try {
      const data = await api.graphExplore({
        depth: opts.depth ?? depth,
        limit: 75,
        includeWaypoints: opts.includeWaypoints ?? includeWp,
        ...opts,
      });
      setGraph(data);
      setSelectedNodeId(data.center || data.nodes[0]?.id || null);
      setSelectedEdgeId(null);
      setHiddenLabels(new Set());
    } catch (e) {
      setError(e);
    } finally {
      setLoading(false);
    }
  }, [depth, includeWp]);

  useEffect(() => {
    api.graphPresets().then(setPresets).catch(() => {});
    loadExplore({ label: "Route", key: "VOL_CDG_DXB" });
  }, []); // eslint-disable-line react-hooks/exhaustive-deps

  // Autocomplétion Neo4j
  useEffect(() => {
    const t = setTimeout(() => {
      api.graphSearch(searchText).then(setSearchResults).catch(() => {});
    }, 180);
    return () => clearTimeout(t);
  }, [searchText]);

  // Expansion d'un nœud (+1 hop, double-clic ou bouton)
  const expandFromNode = useCallback(async (nodeId) => {
    if (!nodeId || expanding) return;
    setExpanding(true);
    try {
      const sub = await api.graphExpand(nodeId, { limit: 35, includeWaypoints: includeWp });
      setGraph((prev) => {
        const nodeMap = new Map(prev.nodes.map((n) => [n.id, n]));
        sub.nodes.forEach((n) => { if (!nodeMap.has(n.id)) nodeMap.set(n.id, n); });
        const edgeMap = new Map(prev.edges.map((e) => [e.id, e]));
        sub.edges.forEach((e) => { if (!edgeMap.has(e.id)) edgeMap.set(e.id, e); });
        const nodes = [...nodeMap.values()];
        const edges = [...edgeMap.values()];
        const label_counts = {}, rel_counts = {};
        nodes.forEach((n) => { label_counts[n.label] = (label_counts[n.label] || 0) + 1; });
        edges.forEach((e) => { rel_counts[e.type] = (rel_counts[e.type] || 0) + 1; });
        return {
          ...prev,
          nodes,
          edges,
          stats: { ...prev.stats, label_counts, rel_counts },
        };
      });
      simRef.current.alpha = Math.max(simRef.current.alpha, 0.7);
    } catch (e) {
      setError(e);
    } finally {
      setExpanding(false);
    }
  }, [expanding, includeWp]);

  // Visibilité filtrée par étiquettes
  const visibleNodes = useMemo(
    () => graph.nodes.filter((n) => !hiddenLabels.has(n.label)),
    [graph.nodes, hiddenLabels],
  );
  const visibleNodeIds = useMemo(() => new Set(visibleNodes.map((n) => n.id)), [visibleNodes]);
  const visibleEdges = useMemo(
    () => graph.edges.filter((e) => visibleNodeIds.has(e.source) && visibleNodeIds.has(e.target)),
    [graph.edges, visibleNodeIds],
  );

  // Pré-calcul des courbures pour arêtes parallèles entre les mêmes nœuds
  const edgeCurves = useMemo(() => {
    const groups = new Map();
    visibleEdges.forEach((e) => {
      const a = e.source < e.target ? e.source : e.target;
      const b = e.source < e.target ? e.target : e.source;
      const k = `${a}|${b}`;
      if (!groups.has(k)) groups.set(k, []);
      groups.get(k).push(e);
    });
    const curves = new Map();
    groups.forEach((list) => {
      const m = list.length;
      list.forEach((e, idx) => {
        if (e.source === e.target) { curves.set(e.id, 45 + idx * 18); return; }
        if (m === 1) { curves.set(e.id, 0); return; }
        const step = 28;
        const offset = (idx - (m - 1) / 2) * step;
        curves.set(e.id, e.source < e.target ? offset : -offset);
      });
    });
    return curves;
  }, [visibleEdges]);

  renderStateRef.current = { center: graph.center, hovered, selectedNodeId, selectedEdgeId, showLinkLabels, layoutMode, edgeCurves };

  // Initialisation / mise à jour des positions dans simRef lors du changement de graphe ou de layout
  useEffect(() => {
    const sim = simRef.current;
    const oldPos = sim.pos;
    const newPos = new Map();
    const center = graph.center;

    // Distance au centre (BFS) pour le layout radial
    const hop = new Map();
    if (center) {
      hop.set(center, 0);
      const q = [center];
      while (q.length) {
        const u = q.shift();
        const d = hop.get(u);
        visibleEdges.forEach((e) => {
          const v = e.source === u ? e.target : e.target === u ? e.source : null;
          if (v && !hop.has(v)) { hop.set(v, d + 1); q.push(v); }
        });
      }
    }

    const byHop = { 0: [], 1: [], 2: [], 3: [] };
    const byLbl = {};
    visibleNodes.forEach((n) => {
      const h = Math.min(3, hop.get(n.id) ?? 2);
      byHop[h].push(n.id);
      (byLbl[n.label] = byLbl[n.label] || []).push(n.id);
    });
    const lblKeys = Object.keys(byLbl);

    visibleNodes.forEach((n, idx) => {
      const existing = oldPos.get(n.id);
      if (layoutMode === "radial") {
        const h = Math.min(3, hop.get(n.id) ?? 2);
        if (h === 0) {
          newPos.set(n.id, { x: 0, y: 0, vx: 0, vy: 0, fx: 0, fy: 0 });
        } else {
          const list = byHop[h];
          const k = list.indexOf(n.id);
          const ang = (2 * Math.PI * k) / Math.max(1, list.length) - Math.PI / 2;
          const r = h === 1 ? 155 : h === 2 ? 295 : 390;
          newPos.set(n.id, { x: Math.cos(ang) * r, y: Math.sin(ang) * r, vx: 0, vy: 0, fx: null, fy: null });
        }
      } else if (layoutMode === "cluster") {
        if (n.id === center) {
          newPos.set(n.id, { x: 0, y: 0, vx: 0, vy: 0, fx: 0, fy: 0 });
        } else {
          const li = lblKeys.indexOf(n.label);
          const cxAng = (2 * Math.PI * li) / Math.max(1, lblKeys.length);
          const cx = Math.cos(cxAng) * 230, cy = Math.sin(cxAng) * 200;
          const grp = byLbl[n.label];
          const gi = grp.indexOf(n.id);
          const gAng = (2 * Math.PI * gi) / Math.max(1, grp.length);
          const gr = grp.length === 1 ? 0 : 45 + Math.min(75, grp.length * 6);
          newPos.set(n.id, { x: cx + Math.cos(gAng) * gr, y: cy + Math.sin(gAng) * gr, vx: 0, vy: 0, fx: null, fy: null });
        }
      } else if (existing) {
        newPos.set(n.id, { ...existing, fx: n.id === center ? 0 : existing.fx, fy: n.id === center ? 0 : existing.fy });
      } else if (n.id === center) {
        newPos.set(n.id, { x: 0, y: 0, vx: 0, vy: 0, fx: null, fy: null });
      } else {
        const ang = (2.39996 * idx);
        const rad = 70 + 26 * Math.sqrt(idx + 1);
        newPos.set(n.id, { x: Math.cos(ang) * rad, y: Math.sin(ang) * rad, vx: 0, vy: 0, fx: null, fy: null });
      }
    });

    sim.nodes = visibleNodes;
    sim.edges = visibleEdges;
    sim.pos = newPos;
    sim.alpha = 1;
    if (oldPos.size === 0 || layoutMode !== "force") {
      sim.cam = { x: 0, y: 0, scale: visibleNodes.length > 50 ? 0.78 : 0.95 };
      setZoomPct(Math.round(sim.cam.scale * 100));
    }
  }, [visibleNodes, visibleEdges, graph.center, layoutMode]);

  // Boucle de simulation & rendu Canvas 60fps
  useEffect(() => {
    let raf = 0;
    const resize = () => {
      const wrap = wrapRef.current, c = canvasRef.current;
      if (!wrap || !c) return;
      const rect = wrap.getBoundingClientRect();
      const dpr = window.devicePixelRatio || 1;
      c.width = Math.max(300, Math.floor(rect.width * dpr));
      c.height = Math.max(360, Math.floor(rect.height * dpr));
      simRef.current.size = { w: rect.width, h: rect.height };
    };
    resize();
    const ro = typeof ResizeObserver !== "undefined" && wrapRef.current ? new ResizeObserver(resize) : null;
    if (ro && wrapRef.current) ro.observe(wrapRef.current);
    window.addEventListener("resize", resize);

    const step = () => {
      const sim = simRef.current;
      const { nodes, edges, pos, size } = sim;
      const { center, hovered: hov, selectedNodeId: selNode, selectedEdgeId: selEdge, showLinkLabels: showLbl, layoutMode: layMode, edgeCurves: curvesMap } = renderStateRef.current;

      // Simulation physique en mode force
      if (layMode === "force" && sim.alpha > 0.01 && nodes.length > 0) {
        const kRep = 4400;
        const nLen = nodes.length;
        for (let i = 0; i < nLen; i++) {
          const a = nodes[i], pa = pos.get(a.id);
          if (!pa) continue;
          // Gravité douce vers le centre
          pa.vx += -pa.x * 0.012 * sim.alpha;
          pa.vy += -pa.y * 0.012 * sim.alpha;
          for (let j = i + 1; j < nLen; j++) {
            const b = nodes[j], pb = pos.get(b.id);
            if (!pb) continue;
            let dx = pa.x - pb.x, dy = pa.y - pb.y;
            let d2 = dx * dx + dy * dy;
            if (d2 < 1) { dx = (Math.random() - 0.5) * 2; dy = (Math.random() - 0.5) * 2; d2 = dx * dx + dy * dy; }
            const d = Math.sqrt(d2);
            const f = (kRep / (d2 + 120)) * sim.alpha;
            const minDist = (a.id === center || b.id === center ? 62 : 50);
            const push = d < minDist ? (minDist - d) * 0.25 : 0;
            const fx = (dx / d) * (f + push), fy = (dy / d) * (f + push);
            pa.vx += fx; pa.vy += fy;
            pb.vx -= fx; pb.vy -= fy;
          }
        }
        // Ressorts des arêtes
        for (let i = 0; i < edges.length; i++) {
          const e = edges[i], pa = pos.get(e.source), pb = pos.get(e.target);
          if (!pa || !pb || pa === pb) continue;
          const dx = pb.x - pa.x, dy = pb.y - pa.y;
          const d = Math.hypot(dx, dy) || 1;
          const targetLen = (e.source === center || e.target === center) ? 145 : 115;
          const f = (d - targetLen) * 0.032 * sim.alpha;
          const fx = (dx / d) * f, fy = (dy / d) * f;
          pa.vx += fx; pa.vy += fy;
          pb.vx -= fx; pb.vy -= fy;
        }
        for (let i = 0; i < nLen; i++) {
          const n = nodes[i], p = pos.get(n.id);
          if (!p) continue;
          if (p.fx != null) { p.x = p.fx; p.y = p.fy; p.vx = 0; p.vy = 0; }
          else {
            p.vx *= 0.82; p.vy *= 0.82;
            p.x += Math.max(-18, Math.min(18, p.vx));
            p.y += Math.max(-18, Math.min(18, p.vy));
          }
        }
        sim.alpha *= 0.985;
      }

      // Dessin Canvas
      const c = canvasRef.current;
      if (c) {
        const ctx = c.getContext("2d");
        const dpr = window.devicePixelRatio || 1;
        ctx.save();
        ctx.scale(dpr, dpr);
        ctx.clearRect(0, 0, size.w, size.h);

        // Voisinage actif si un nœud est survolé
        const focusNode = hov.type === "node" ? hov.id : null;
        const focusNeighbors = new Set();
        if (focusNode) {
          focusNeighbors.add(focusNode);
          edges.forEach((e) => {
            if (e.source === focusNode) focusNeighbors.add(e.target);
            if (e.target === focusNode) focusNeighbors.add(e.source);
          });
        }

        ctx.translate(size.w / 2 + sim.cam.x, size.h / 2 + sim.cam.y);
        ctx.scale(sim.cam.scale, sim.cam.scale);

        // 1. Arêtes
        edges.forEach((e) => {
          const p1 = pos.get(e.source), p2 = pos.get(e.target);
          if (!p1 || !p2) return;
          const isSel = selEdge === e.id;
          const isHov = hov.type === "edge" && hov.id === e.id;
          const isRelToFocus = focusNode && (e.source === focusNode || e.target === focusNode);
          const dim = focusNode && !isRelToFocus;

          const rTarget = e.target === center ? 26 : 19;
          const curve = curvesMap.get(e.id) || 0;

          ctx.save();
          ctx.globalAlpha = dim ? 0.1 : isSel || isHov || isRelToFocus ? 0.95 : 0.48;
          ctx.strokeStyle = isSel ? "#d97706" : isHov || isRelToFocus ? "#3f3f46" : "#a1a1aa";
          ctx.lineWidth = isSel || isHov ? 2.4 : isRelToFocus ? 1.8 : 1.15;

          const dx = p2.x - p1.x, dy = p2.y - p1.y;
          const dist = Math.hypot(dx, dy) || 1;
          const mx = (p1.x + p2.x) / 2, my = (p1.y + p2.y) / 2;
          const nx = -dy / dist, ny = dx / dist;
          const cx = mx + nx * curve, cy = my + ny * curve;

          // Point d'arrivée sur le périmètre du nœud cible
          const tdx = p2.x - cx, tdy = p2.y - cy;
          const td = Math.hypot(tdx, tdy) || 1;
          const ex = p2.x - (tdx / td) * (rTarget + 3);
          const ey = p2.y - (tdy / td) * (rTarget + 3);

          ctx.beginPath();
          if (e.source === e.target) {
            ctx.arc(p1.x, p1.y - 28, 18, 0, Math.PI * 2);
          } else if (curve === 0) {
            ctx.moveTo(p1.x, p1.y);
            ctx.lineTo(ex, ey);
          } else {
            ctx.moveTo(p1.x, p1.y);
            ctx.quadraticCurveTo(cx, cy, ex, ey);
          }
          ctx.stroke();

          // Flèche directionnelle
          if (e.source !== e.target) {
            const ang = Math.atan2(tdy, tdx);
            const ah = 7;
            ctx.fillStyle = ctx.strokeStyle;
            ctx.beginPath();
            ctx.moveTo(ex, ey);
            ctx.lineTo(ex - ah * Math.cos(ang - 0.45), ey - ah * Math.sin(ang - 0.45));
            ctx.lineTo(ex - ah * Math.cos(ang + 0.45), ey - ah * Math.sin(ang + 0.45));
            ctx.closePath();
            ctx.fill();
          }

          // Libellé de relation sur l'arête
          if (showLbl && (sim.cam.scale > 0.45 || isSel || isHov || isRelToFocus) && !dim) {
            const lx = e.source === e.target ? p1.x : (0.25 * p1.x + 0.5 * cx + 0.25 * p2.x);
            const ly = e.source === e.target ? p1.y - 48 : (0.25 * p1.y + 0.5 * cy + 0.25 * p2.y);
            let ang = Math.atan2(dy, dx);
            if (ang > Math.PI / 2 || ang < -Math.PI / 2) ang += Math.PI;
            ctx.translate(lx, ly);
            ctx.rotate(ang);
            ctx.font = "600 8.5px Inter, system-ui, sans-serif";
            const tw = ctx.measureText(e.type).width;
            ctx.fillStyle = isSel ? "rgba(254,243,199,0.95)" : "rgba(255,255,255,0.92)";
            ctx.fillRect(-tw / 2 - 4, -6, tw + 8, 12);
            ctx.fillStyle = isSel ? "#92400e" : isHov || isRelToFocus ? "#18181b" : "#71717a";
            ctx.textAlign = "center";
            ctx.textBaseline = "middle";
            ctx.fillText(e.type, 0, 0.5);
          }
          ctx.restore();
        });

        // 2. Nœuds
        nodes.forEach((n) => {
          const p = pos.get(n.id);
          if (!p) return;
          const isCenter = n.id === center;
          const isSel = n.id === selNode;
          const isHov = hov.type === "node" && hov.id === n.id;
          const dim = focusNode && !focusNeighbors.has(n.id);
          const col = nodeColor(n.label);
          const r = isCenter ? 25 : Math.min(22, 16 + Math.min(6, Math.sqrt(n.degree || 1) * 0.9));

          ctx.save();
          ctx.globalAlpha = dim ? 0.16 : 1;

          // Halo Bloom autour du nœud central / sélectionné
          if (isCenter || isSel || isHov) {
            ctx.beginPath();
            ctx.arc(p.x, p.y, r + 7, 0, Math.PI * 2);
            ctx.fillStyle = hexRgba(isSel ? "#f59e0b" : col, 0.2);
            ctx.fill();
          }

          // Corps du nœud
          ctx.beginPath();
          ctx.arc(p.x, p.y, r, 0, Math.PI * 2);
          ctx.fillStyle = col;
          ctx.shadowColor = "rgba(0,0,0,0)";
          ctx.shadowBlur = 0;
          ctx.fill();
          ctx.shadowBlur = 0;

          // Bordure
          ctx.lineWidth = isSel ? 3 : isCenter ? 2.5 : 1.6;
          ctx.strokeStyle = isSel ? "#d97706" : isCenter ? "#18181b" : "#ffffff";
          ctx.stroke();

          // Texte centré dans le cercle (comme Member 62)
          const txt = n.caption.length > 9 ? n.caption.slice(0, 8) + "…" : n.caption;
          ctx.fillStyle = "#08113a";
          ctx.font = `700 ${isCenter ? 10.5 : txt.length > 6 ? 8 : 9.5}px Inter, system-ui, sans-serif`;
          ctx.textAlign = "center";
          ctx.textBaseline = "middle";
          ctx.fillText(txt, p.x, p.y + 0.5);

          // Étiquette du type / sous-titre au zoom suffisant ou survol
          if (isCenter || isSel || isHov || sim.cam.scale >= 1.05) {
            ctx.font = "500 9px Inter, system-ui, sans-serif";
            const labelTxt = n.label === "Route" || n.label === "Airport" ? n.title.slice(0, 26) : `${n.label}`;
            const tw = ctx.measureText(labelTxt).width;
            ctx.fillStyle = "rgba(255,255,255,0.92)";
            ctx.fillRect(p.x - tw / 2 - 5, p.y + r + 5, tw + 10, 14);
            ctx.fillStyle = "#3f3f46";
            ctx.fillText(labelTxt, p.x, p.y + r + 12);
          }
          ctx.restore();
        });

        ctx.restore();
      }

      raf = requestAnimationFrame(step);
    };

    raf = requestAnimationFrame(step);
    return () => { cancelAnimationFrame(raf); window.removeEventListener("resize", resize); ro?.disconnect(); };
  }, []);

  // Conversion coordonnées écran -> monde du graphe
  const screenToWorld = (clientX, clientY) => {
    const c = canvasRef.current;
    if (!c) return { x: 0, y: 0 };
    const rect = c.getBoundingClientRect();
    const sim = simRef.current;
    return {
      x: (clientX - rect.left - sim.size.w / 2 - sim.cam.x) / sim.cam.scale,
      y: (clientY - rect.top - sim.size.h / 2 - sim.cam.y) / sim.cam.scale,
    };
  };

  const hitTest = (wx, wy) => {
    const sim = simRef.current;
    // Nœuds d'abord (du haut vers le bas)
    for (let i = sim.nodes.length - 1; i >= 0; i--) {
      const n = sim.nodes[i], p = sim.pos.get(n.id);
      if (!p) continue;
      const r = (n.id === graph.center ? 25 : 21) + 4;
      if (Math.hypot(wx - p.x, wy - p.y) <= r) return { type: "node", id: n.id, item: n };
    }
    // Arêtes ensuite
    for (let i = sim.edges.length - 1; i >= 0; i--) {
      const e = sim.edges[i], p1 = sim.pos.get(e.source), p2 = sim.pos.get(e.target);
      if (!p1 || !p2) continue;
      const curve = edgeCurves.get(e.id) || 0;
      const dx = p2.x - p1.x, dy = p2.y - p1.y, dist = Math.hypot(dx, dy) || 1;
      const cx = (p1.x + p2.x) / 2 + (-dy / dist) * curve;
      const cy = (p1.y + p2.y) / 2 + (dx / dist) * curve;
      if (distToQuad(wx, wy, p1.x, p1.y, cx, cy, p2.x, p2.y) <= 8 / sim.cam.scale) {
        return { type: "edge", id: e.id, item: e };
      }
    }
    return { type: null, id: null, item: null };
  };

  const onPointerDown = (e) => {
    const { x, y } = screenToWorld(e.clientX, e.clientY);
    const hit = hitTest(x, y);
    const sim = simRef.current;
    sim.moved = false;
    if (hit.type === "node") {
      sim.dragNode = hit.id;
      const p = sim.pos.get(hit.id);
      if (p) { p.fx = p.x; p.fy = p.y; }
    } else {
      sim.panStart = { x: e.clientX - sim.cam.x, y: e.clientY - sim.cam.y };
    }
  };

  const onPointerMove = (e) => {
    const sim = simRef.current;
    if (sim.dragNode) {
      sim.moved = true;
      const { x, y } = screenToWorld(e.clientX, e.clientY);
      const p = sim.pos.get(sim.dragNode);
      if (p) { p.x = x; p.y = y; p.fx = x; p.fy = y; }
      sim.alpha = Math.max(sim.alpha, 0.35);
      return;
    }
    if (sim.panStart) {
      sim.moved = true;
      sim.cam.x = e.clientX - sim.panStart.x;
      sim.cam.y = e.clientY - sim.panStart.y;
      return;
    }
    const { x, y } = screenToWorld(e.clientX, e.clientY);
    const hit = hitTest(x, y);
    if (hit.type !== hovered.type || hit.id !== hovered.id) {
      setHovered({ type: hit.type, id: hit.id });
    }
  };

  const onPointerUp = (e) => {
    const sim = simRef.current;
    const wasDrag = sim.moved;
    if (sim.dragNode) {
      // Laisse le nœud déplaçable librement sauf s'il est le centre en radial
      const p = sim.pos.get(sim.dragNode);
      if (p && layoutMode === "force") { p.fx = null; p.fy = null; }
      sim.dragNode = null;
    }
    sim.panStart = null;
    if (!wasDrag) {
      const { x, y } = screenToWorld(e.clientX, e.clientY);
      const hit = hitTest(x, y);
      if (hit.type === "node") {
        setSelectedNodeId(hit.id);
        setSelectedEdgeId(null);
      } else if (hit.type === "edge") {
        setSelectedEdgeId(hit.id);
      }
    }
  };

  const onDoubleClick = (e) => {
    const { x, y } = screenToWorld(e.clientX, e.clientY);
    const hit = hitTest(x, y);
    if (hit.type === "node") expandFromNode(hit.id);
  };

  const applyZoom = (factor, anchorClientX = null, anchorClientY = null) => {
    const sim = simRef.current;
    const oldScale = sim.cam.scale;
    const nextScale = Math.max(0.25, Math.min(2.6, oldScale * factor));
    if (anchorClientX != null && canvasRef.current) {
      const rect = canvasRef.current.getBoundingClientRect();
      const sx = anchorClientX - rect.left - sim.size.w / 2;
      const sy = anchorClientY - rect.top - sim.size.h / 2;
      sim.cam.x = sx - ((sx - sim.cam.x) / oldScale) * nextScale;
      sim.cam.y = sy - ((sy - sim.cam.y) / oldScale) * nextScale;
    }
    sim.cam.scale = nextScale;
    setZoomPct(Math.round(nextScale * 100));
  };

  const onWheel = (e) => {
    e.preventDefault();
    applyZoom(e.deltaY < 0 ? 1.12 : 0.89, e.clientX, e.clientY);
  };

  const resetCamera = () => {
    const sim = simRef.current;
    sim.cam = { x: 0, y: 0, scale: visibleNodes.length > 50 ? 0.78 : 0.95 };
    sim.alpha = 0.8;
    setZoomPct(Math.round(sim.cam.scale * 100));
  };

  const exportJson = () => {
    const blob = new Blob([JSON.stringify({ nodes: visibleNodes, edges: visibleEdges }, null, 2)], { type: "application/json" });
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = `aeronav-graph-${selectedNode?.key || "export"}.json`;
    a.click();
  };

  const toggleLabelChip = (lbl) => {
    setHiddenLabels((prev) => {
      const next = new Set(prev);
      next.has(lbl) ? next.delete(lbl) : next.add(lbl);
      return next;
    });
  };

  const centerNode = useMemo(() => graph.nodes.find((n) => n.id === graph.center), [graph.nodes, graph.center]);
  const selectedNode = useMemo(() => graph.nodes.find((n) => n.id === selectedNodeId) || centerNode, [graph.nodes, selectedNodeId, centerNode]);
  const selectedEdge = useMemo(() => graph.edges.find((e) => e.id === selectedEdgeId) || null, [graph.edges, selectedEdgeId]);

  const selectedIncident = useMemo(() => {
    if (!selectedNode) return { inCount: 0, outCount: 0, links: [] };
    const byId = new Map(graph.nodes.map((n) => [n.id, n]));
    const links = [];
    let inCount = 0, outCount = 0;
    graph.edges.forEach((e) => {
      if (e.source === selectedNode.id) { outCount++; links.push({ edge: e, dir: "out", other: byId.get(e.target) }); }
      else if (e.target === selectedNode.id) { inCount++; links.push({ edge: e, dir: "in", other: byId.get(e.source) }); }
    });
    return { inCount, outCount, links };
  }, [selectedNode, graph.nodes, graph.edges]);

  const labelEntries = Object.entries(graph.stats?.label_counts || {}).sort((a, b) => b[1] - a[1]);

  return (
    <div className={`${fullscreen ? "fixed inset-4 z-[900]" : "relative"} flex flex-col overflow-hidden rounded-xl border border-zinc-200 bg-white text-zinc-900`}>
      {/* Barre supérieure Bloom */}
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-zinc-200 bg-white px-5 py-3">
        <div className="flex flex-wrap items-center gap-2">
          <span className="inline-flex items-center gap-1.5 rounded-md bg-zinc-100 px-2.5 py-1 text-xs font-medium text-zinc-600">
            <Sparkles size={13} />Explorateur Bloom Neo4j
          </span>
          <div className="flex flex-wrap gap-1.5">
            {presets.map((p) => {
              const active = centerNode?.label === p.label && centerNode?.key === p.key;
              return (
                <button key={`${p.label}:${p.key}`}
                  onClick={() => loadExplore({ label: p.label, key: p.key })}
                  title={p.tag}
                  className={`rounded-full px-3 py-1 text-xs font-medium transition ${active ? "bg-brand-900 text-white" : "bg-white text-zinc-600 hover:bg-zinc-100 hover:text-zinc-900"}`}>
                  {p.title}
                </button>
              );
            })}
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <button onClick={() => setShowLinkLabels((v) => !v)}
            className={`inline-flex items-center gap-1.5 rounded-xl px-3 py-1.5 text-xs font-semibold ring-1 transition ${showLinkLabels ? "bg-brand-50 text-brand-900 ring-brand-500" : "bg-white text-zinc-500 ring-zinc-200"}`}>
            <Tag size={13} />Liens : {showLinkLabels ? "ON" : "OFF"}
          </button>
          <button onClick={() => { const next = !includeWp; setIncludeWp(next); loadExplore({ nodeId: centerNode?.id, includeWaypoints: next }); }}
            className={`inline-flex items-center gap-1.5 rounded-xl px-3 py-1.5 text-xs font-semibold ring-1 transition ${includeWp ? "bg-brand-50 text-brand-900 ring-brand-500" : "bg-white text-zinc-500 ring-zinc-200"}`}>
            <Waypoints size={13} />Waypoints : {includeWp ? "ON" : "OFF"}
          </button>
          <div className="flex rounded-xl bg-white p-0.5 ring-1 ring-zinc-200">
            {[1, 2].map((d) => (
              <button key={d} onClick={() => { setDepth(d); loadExplore({ nodeId: centerNode?.id, depth: d }); }}
                className={`rounded-lg px-2.5 py-1 text-xs font-semibold transition ${depth === d ? "bg-brand-900 text-white" : "text-zinc-600 hover:text-zinc-900"}`}>
                {d} hop{d > 1 ? "s" : ""}
              </button>
            ))}
          </div>
          <button onClick={exportJson}
            className="inline-flex items-center gap-1.5 rounded-xl bg-white px-3 py-1.5 text-xs font-semibold text-zinc-700 ring-1 ring-zinc-200 hover:bg-zinc-100">
            <Download size={13} />Exporter JSON
          </button>
          <button onClick={() => setFullscreen((f) => !f)} title={fullscreen ? "Quitter le plein écran" : "Plein écran"}
            className="rounded-xl bg-white p-1.5 text-zinc-600 ring-1 ring-zinc-200 hover:bg-zinc-100">
            {fullscreen ? <Minimize2 size={15} /> : <Maximize2 size={15} />}
          </button>
        </div>
      </div>

      {/* Corps : Canvas Bloom (gauche) + Inspecteur (droite) */}
      <div className={`grid flex-1 ${fullscreen ? "min-h-0" : "min-h-[640px]"} lg:grid-cols-12`}>
        {/* Panneau graphe */}
        <div className="relative flex flex-col border-b border-zinc-200 lg:col-span-8 lg:border-b-0 lg:border-r">
          {/* En-tête ego network + recherche */}
          <div className="flex flex-wrap items-center justify-between gap-3 px-5 pt-4 pb-2">
            <div>
              <h3 className="text-sm font-semibold text-zinc-900">
                {centerNode ? `${centerNode.title} · ego network` : "Exploration du graphe"}
              </h3>
              <p className="text-xs text-zinc-500">
                {n0(visibleNodes.length)} nœuds visibles · {n0(visibleEdges.length)} relations
                <span className="ml-2 text-zinc-400">· Double-clic sur un nœud pour étendre (+1 hop)</span>
              </p>
            </div>
            <div className="relative flex items-center gap-2">
              <div className="relative">
                <Search size={14} className="pointer-events-none absolute left-3 top-2.5 text-zinc-500" />
                <input
                  value={searchText}
                  onFocus={() => setSearchOpen(true)}
                  onBlur={() => setTimeout(() => setSearchOpen(false), 180)}
                  onChange={(e) => { setSearchText(e.target.value); setSearchOpen(true); }}
                  placeholder="Rechercher (LFPG, A359, ETOPS…)"
                  className="w-60 rounded-xl border border-zinc-200 bg-white py-1.5 pl-8 pr-3 text-xs text-zinc-900 placeholder:text-zinc-400 focus:border-zinc-400 focus:outline-none"
                />
                {searchOpen && searchResults.length > 0 && (
                  <div className="absolute right-0 top-10 z-30 max-h-72 w-80 overflow-y-auto rounded-2xl border border-zinc-200 bg-white p-1.5 shadow-2xl">
                    {searchResults.map((r) => (
                      <button key={r.id}
                        onMouseDown={() => { setSearchText(r.key); setSearchOpen(false); loadExplore({ nodeId: r.id }); }}
                        className="flex w-full items-center gap-2.5 rounded-xl px-2.5 py-2 text-left text-xs hover:bg-zinc-100">
                        <span className="h-2.5 w-2.5 shrink-0 rounded-full" style={{ background: nodeColor(r.label) }} />
                        <div className="min-w-0 flex-1">
                          <p className="truncate font-medium text-zinc-900">{r.title}</p>
                          <p className="truncate text-[0.625rem] text-zinc-500">{r.label} · {r.key} · {r.degree} liens</p>
                        </div>
                      </button>
                    ))}
                  </div>
                )}
              </div>
              <button
                onClick={() => { if (searchResults[0]) loadExplore({ nodeId: searchResults[0].id }); }}
                className="rounded-md bg-brand-900 px-3.5 py-1.5 text-xs font-medium text-white hover:bg-brand-800">
                Inspecter
              </button>
            </div>
          </div>

          {/* Zone Canvas interactive */}
          <div ref={wrapRef}
            className="relative m-4 mt-2 flex-1 overflow-hidden rounded-2xl border border-zinc-200 bg-zinc-50"
            style={{
              minHeight: fullscreen ? 420 : 500,
              backgroundImage: "radial-gradient(rgba(113,113,122,0.22) 1px, transparent 1px)",
              backgroundSize: "22px 22px",
            }}>
            <canvas
              ref={canvasRef}
              onPointerDown={onPointerDown}
              onPointerMove={onPointerMove}
              onPointerUp={onPointerUp}
              onPointerLeave={() => { simRef.current.panStart = null; simRef.current.dragNode = null; setHovered({ type: null, id: null }); }}
              onDoubleClick={onDoubleClick}
              onWheel={onWheel}
              className={`h-full w-full touch-none ${hovered.type ? "cursor-pointer" : "cursor-grab active:cursor-grabbing"}`}
            />

            {(loading || expanding) && (
              <div className="pointer-events-none absolute left-4 top-4 inline-flex items-center gap-2 rounded-full bg-white px-3 py-1.5 text-xs font-medium text-zinc-600 ring-1 ring-zinc-200">
                <span className="h-2 w-2 animate-ping rounded-full bg-sky-400" />
                {expanding ? "Expansion du voisinage…" : "Interrogation du graphe…"}
              </div>
            )}

            {error && (
              <div className="absolute inset-x-4 top-4 rounded-xl border border-red-400/40 bg-red-950/80 px-4 py-2 text-xs text-red-200">
                {error.message}
              </div>
            )}

            {/* Contrôles bas droite (Zoom + Sélecteur de layout, style Bloom) */}
            <div className="absolute bottom-3 right-3 flex flex-col items-end gap-2">
              <div className="flex items-center gap-1 rounded-xl border border-zinc-200 bg-white p-1 backdrop-blur">
                <button onClick={() => applyZoom(0.85)} className="rounded-lg p-1.5 text-zinc-600 hover:bg-zinc-100" title="Zoom -"><Minus size={13} /></button>
                <span className="w-11 text-center text-xs font-semibold tabular-nums text-zinc-700">{zoomPct}%</span>
                <button onClick={() => applyZoom(1.18)} className="rounded-lg p-1.5 text-zinc-600 hover:bg-zinc-100" title="Zoom +"><Plus size={13} /></button>
                <button onClick={resetCamera} className="rounded-lg p-1.5 text-zinc-600 hover:bg-zinc-100" title="Recentrer"><RotateCcw size={13} /></button>
              </div>
              <select
                value={layoutMode}
                onChange={(e) => setLayoutMode(e.target.value)}
                className="rounded-xl border border-zinc-200 bg-white px-3 py-1.5 text-xs font-medium text-zinc-700 backdrop-blur focus:border-zinc-400 focus:outline-none">
                <option value="force">Disposition par forces</option>
                <option value="radial">Disposition radiale (ego)</option>
                <option value="cluster">Regroupement par type</option>
              </select>
            </div>
          </div>
        </div>

        {/* Panneau droit : Node & Link Intelligence */}
        <div className="flex flex-col justify-between gap-4 overflow-y-auto bg-white p-5 lg:col-span-4">
          {selectedNode ? (
            <div className="space-y-4">
              <div>
                <p className="text-[0.6875rem] font-semibold uppercase tracking-wider text-zinc-500">Intelligence du nœud</p>
                <h4 className="mt-1 text-xl font-bold text-zinc-600">{selectedNode.title}</h4>
                <div className="mt-2 flex flex-wrap gap-1.5">
                  <span className="rounded-full px-2.5 py-0.5 text-[0.6875rem] font-bold text-navy-900" style={{ background: nodeColor(selectedNode.label) }}>
                    {selectedNode.label}
                  </span>
                  <span className="rounded-full bg-zinc-100 px-2.5 py-0.5 text-[0.6875rem] font-medium text-zinc-700">
                    {selectedNode.key}
                  </span>
                  {selectedNode.id === graph.center && (
                    <span className="rounded-full bg-amber-400/20 px-2.5 py-0.5 text-[0.6875rem] font-semibold text-amber-300 ring-1 ring-amber-400/30">
                      Nœud inspecté
                    </span>
                  )}
                </div>
              </div>

              {/* 4 cartes métriques (style screenshot) */}
              <div className="grid grid-cols-2 gap-2.5">
                <div className="rounded-2xl border border-zinc-200 bg-zinc-50 p-3">
                  <p className="text-[0.6875rem] text-zinc-500">Degré total (Neo4j)</p>
                  <p className="mt-0.5 text-xl font-semibold text-zinc-900">{n0(selectedNode.degree)}</p>
                  <p className="text-[0.625rem] text-zinc-400">liens en base</p>
                </div>
                <div className="rounded-2xl border border-zinc-200 bg-zinc-50 p-3">
                  <p className="text-[0.6875rem] text-zinc-500">Liens visibles</p>
                  <p className="mt-0.5 text-xl font-semibold text-zinc-900">{n0(selectedIncident.links.length)}</p>
                  <p className="text-[0.625rem] text-zinc-400">{selectedIncident.outCount} sort. · {selectedIncident.inCount} entr.</p>
                </div>
                {selectedNode.id === graph.center && (
                  <>
                    <div className="rounded-2xl border border-zinc-200 bg-zinc-50 p-3">
                      <p className="text-[0.6875rem] text-zinc-500">Portée 2-hop</p>
                      <p className="mt-0.5 text-xl font-semibold text-zinc-900">{n0(graph.stats?.two_hop_reach || 0)}</p>
                      <p className="text-[0.625rem] text-zinc-400">nœuds atteignables</p>
                    </div>
                    <div className="rounded-2xl border border-zinc-200 bg-zinc-50 p-3">
                      <p className="text-[0.6875rem] text-zinc-500">Sous-graphe</p>
                      <p className="mt-0.5 text-xl font-semibold text-zinc-900">{n0(graph.edges.length)}</p>
                      <p className="text-[0.625rem] text-zinc-400">arêtes induites</p>
                    </div>
                  </>
                )}
              </div>

              {/* Actions Bloom */}
              <div className="flex gap-2">
                <button onClick={() => loadExplore({ nodeId: selectedNode.id })}
                  className="inline-flex flex-1 items-center justify-center gap-1.5 rounded-md bg-brand-900 px-3 py-2 text-xs font-medium text-white hover:bg-brand-800">
                  <Crosshair size={14} />Centrer l'ego-graphe
                </button>
                <button onClick={() => expandFromNode(selectedNode.id)} disabled={expanding}
                  className="inline-flex flex-1 items-center justify-center gap-1.5 rounded-md bg-white px-3 py-2 text-xs font-medium text-zinc-900 ring-1 ring-zinc-200 hover:bg-zinc-50 disabled:opacity-50">
                  <Expand size={14} />Étendre (+1 hop)
                </button>
              </div>

              {/* Propriétés du nœud */}
              <div className="rounded-2xl border border-zinc-200 bg-zinc-50 p-3">
                <p className="mb-2 text-[0.6875rem] font-semibold uppercase tracking-wider text-zinc-500">Propriétés Neo4j</p>
                <div className="max-h-44 space-y-1.5 overflow-y-auto pr-1 text-xs">
                  {Object.entries(selectedNode.props || {}).map(([k, v]) => (
                    <div key={k} className="flex items-start justify-between gap-3 border-b border-zinc-100 pb-1 last:border-0">
                      <span className="shrink-0 font-mono text-[0.6875rem] text-zinc-500">{k}</span>
                      <span className="break-all text-right font-medium text-zinc-900">
                        {typeof v === "boolean" ? (v ? "oui" : "non") : Array.isArray(v) ? v.join(", ") : String(v ?? "—")}
                      </span>
                    </div>
                  ))}
                </div>
              </div>

              {/* Lien sélectionné ou liste rapide des relations */}
              <div className="rounded-2xl border border-zinc-200 bg-zinc-50 p-3">
                <div className="mb-1.5 flex items-center justify-between">
                  <p className="flex items-center gap-1.5 text-[0.6875rem] font-semibold uppercase tracking-wider text-zinc-500">
                    <GitBranch size={12} />{selectedEdge ? "Lien sélectionné" : "Relations du nœud (cliquer sur un lien)"}
                  </p>
                  {selectedEdge && (
                    <button onClick={() => setSelectedEdgeId(null)} className="text-[0.6875rem] text-zinc-600 hover:underline">
                      Tout voir
                    </button>
                  )}
                </div>
                {selectedEdge ? (
                  <div className="space-y-1.5 text-xs">
                    <div className="flex flex-wrap items-center gap-1.5 font-semibold text-amber-300">
                      <span>{graph.nodes.find((n) => n.id === selectedEdge.source)?.caption}</span>
                      <span className="rounded bg-amber-400/20 px-1.5 py-0.5 font-mono text-[0.625rem]">-[:{selectedEdge.type}]-&gt;</span>
                      <span>{graph.nodes.find((n) => n.id === selectedEdge.target)?.caption}</span>
                    </div>
                    {Object.keys(selectedEdge.props || {}).length > 0 ? (
                      Object.entries(selectedEdge.props).map(([k, v]) => (
                        <div key={k} className="flex justify-between gap-2 text-[0.6875rem]">
                          <span className="font-mono text-zinc-500">{k}</span>
                          <span className="text-zinc-900">{String(v)}</span>
                        </div>
                      ))
                    ) : (
                      <p className="text-[0.6875rem] text-zinc-500">Aucune propriété portée par cette relation.</p>
                    )}
                  </div>
                ) : (
                  <div className="max-h-32 space-y-1 overflow-y-auto pr-1 text-[0.6875rem]">
                    {selectedIncident.links.slice(0, 20).map(({ edge, dir, other }) => (
                      <button key={edge.id}
                        onClick={() => setSelectedEdgeId(edge.id)}
                        className="flex w-full items-center justify-between gap-2 rounded-lg px-2 py-1 text-left hover:bg-zinc-100">
                        <span className="truncate font-mono text-zinc-600">{dir === "out" ? `-[:${edge.type}]->` : `<-[:${edge.type}]-`}</span>
                        <span className="truncate font-medium text-zinc-700">{other?.caption || "?"}</span>
                      </button>
                    ))}
                  </div>
                )}
              </div>
            </div>
          ) : (
            <p className="text-sm text-zinc-500">Cliquez sur un nœud du graphe pour afficher ses propriétés.</p>
          )}

          {/* Légende / filtres par type de nœud (style Community connections) */}
          <div className="border-t border-zinc-200 pt-3">
            <p className="mb-2 flex items-center justify-between text-[0.6875rem] font-semibold uppercase tracking-wider text-zinc-500">
              <span className="inline-flex items-center gap-1.5"><Compass size={12} />Types de nœuds (cliquer pour filtrer)</span>
              {hiddenLabels.size > 0 && (
                <button onClick={() => setHiddenLabels(new Set())} className="text-zinc-600 hover:underline">Tout afficher</button>
              )}
            </p>
            <div className="flex flex-wrap gap-1.5">
              {labelEntries.map(([lbl, cnt]) => {
                const hidden = hiddenLabels.has(lbl);
                const col = nodeColor(lbl);
                return (
                  <button key={lbl} onClick={() => toggleLabelChip(lbl)}
                    className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 text-[0.6875rem] font-semibold transition ring-1 ${hidden ? "bg-white text-zinc-400 ring-zinc-200 opacity-55" : "bg-white text-zinc-700 ring-zinc-200 hover:bg-zinc-50"}`}>
                    <span className="h-2 w-2 rounded-full" style={{ background: col }} />
                    {lbl} : {cnt}
                    {hidden ? <EyeOff size={11} /> : <Eye size={11} className="opacity-50" />}
                  </button>
                );
              })}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
