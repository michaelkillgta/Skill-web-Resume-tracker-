"use client";

import React, { useState, useEffect, useRef } from "react";
import * as d3 from "d3";

const isGraphDataEqual = (g1, g2) => {
  if (!g1 || !g2) return false;
  const nodes1 = g1.nodes || [];
  const nodes2 = g2.nodes || [];
  const links1 = g1.links || [];
  const links2 = g2.links || [];
  
  if (nodes1.length !== nodes2.length) return false;
  if (links1.length !== links2.length) return false;
  
  const n1Map = new Map(nodes1.map(n => [n.id, n.reviewed]));
  for (const n of nodes2) {
    if (!n1Map.has(n.id)) return false;
    if (n1Map.get(n.id) !== n.reviewed) return false;
  }
  
  const l1Set = new Set(links1.map(l => {
    const sid = typeof l.source === 'object' ? l.source.id : l.source;
    const tid = typeof l.target === 'object' ? l.target.id : l.target;
    return `${sid}->${tid}`;
  }));
  for (const l of links2) {
    const sid = typeof l.source === 'object' ? l.source.id : l.source;
    const tid = typeof l.target === 'object' ? l.target.id : l.target;
    if (!l1Set.has(`${sid}->${tid}`)) return false;
  }
  
  return true;
};

/** e.g. 4.166666… → "4.2", 3.0 → "3" */
const formatYears = (years) => {
  const n = Number(years);
  if (!Number.isFinite(n) || n <= 0) return "0";
  const rounded = Math.round(n * 10) / 10;
  return rounded % 1 === 0 ? String(Math.round(rounded)) : rounded.toFixed(1);
};

export default function Home() {
  const API_BASE = typeof window !== "undefined" ? `http://${window.location.hostname}:8000` : "http://127.0.0.1:8000";
  // Navigation State
  const [activeTab, setActiveTab] = useState("search"); // 'search' | 'graph' | 'database' | 'challenge'

  // Application Data State
  const [candidates, setCandidates] = useState([]);
  const [graphData, setGraphData] = useState({ nodes: [], links: [] });
  const [searchQuery, setSearchQuery] = useState("");
  const [isSearching, setIsSearching] = useState(false);
  const [searchBlueprint, setSearchBlueprint] = useState(null);
  const [searchResults, setSearchResults] = useState([]);
  const [searchTrace, setSearchTrace] = useState([]);
  
  const [uploadingFiles, setUploadingFiles] = useState([]);
  const [isDragging, setIsDragging] = useState(false);
  const [apiOnline, setApiOnline] = useState(true);
  
  // Model selection state
  const [availableModels, setAvailableModels] = useState([]);
  const [selectedModel, setSelectedModel] = useState("gemma4:latest");
  const [isGmailSyncing, setIsGmailSyncing] = useState(false);

  // Detail Drawer State
  const [activeCandidate, setActiveCandidate] = useState(null);
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [drawerTab, setDrawerTab] = useState("matrix"); // 'matrix' | 'markdown'

  // Challenge Arena State
  const [challengeStatus, setChallengeStatus] = useState("idle");
  const [challengeLogs, setChallengeLogs] = useState("");
  const [challengeElapsed, setChallengeElapsed] = useState(0.0);
  const [challengeResults, setChallengeResults] = useState([]);
  const [challengeAudit, setChallengeAudit] = useState({
    honeypots_count: 0,
    consulting_count: 0,
    honeypots_in_top100_count: 0,
    scanned_count: 0,
    elapsed_seconds: null,
  });
  const [validationErrors, setValidationErrors] = useState([]);
  const [isPollingChallenge, setIsPollingChallenge] = useState(false);
  const [challengeSearchQuery, setChallengeSearchQuery] = useState("");

  // Pool & Graph Filter State
  const [poolStats, setPoolStats] = useState({ total_scanned: 0, verified_in_db: 0, fake_removed: 0, ingest_status: "idle" });
  const [graphQuery, setGraphQuery] = useState("");
  const [graphMeta, setGraphMeta] = useState(null);
  const [isGraphSearching, setIsGraphSearching] = useState(false);
  const [isPoolIngesting, setIsPoolIngesting] = useState(false);
  const [graphSearchError, setGraphSearchError] = useState("");
  const [graphSize, setGraphSize] = useState({ width: 800, height: 500 });
  const graphContainerRef = useRef(null);
  const graphFilteredRef = useRef(false);
  const poolStatsRef = useRef(poolStats);

  const isShowAllGraphQuery = (query) => {
    const q = (query || "").trim().toLowerCase();
    return !q || ["all", "*", "everyone", "show all", "show everyone"].includes(q);
  };

  useEffect(() => {
    poolStatsRef.current = poolStats;
  }, [poolStats]);

  const fetchPoolStats = async () => {
    try {
      const res = await fetch(`${API_BASE}/api/pool/stats`);
      if (res.ok) {
        const data = await res.json();
        setPoolStats(data);
        if (data.ingest_status === "running") setIsPoolIngesting(true);
        else if (data.ingest_status === "completed" || data.ingest_status === "failed") setIsPoolIngesting(false);
      }
    } catch (err) {
      console.warn("Could not fetch pool stats");
    }
  };

  const fetchGraphByQuery = async (query) => {
    setIsGraphSearching(true);
    setGraphSearchError("");
    const showAll = isShowAllGraphQuery(query);
    try {
      const url = showAll
        ? `${API_BASE}/api/graph`
        : `${API_BASE}/api/graph?query=${encodeURIComponent(query.trim())}&limit=200`;
      const controller = new AbortController();
      const timeout = setTimeout(() => controller.abort(), 180000);
      const res = await fetch(url, { signal: controller.signal });
      clearTimeout(timeout);
      if (res.ok) {
        const data = await res.json();
        setGraphData(prev => {
          if (isGraphDataEqual(prev, data)) return prev;
          return { nodes: data.nodes || [], links: data.links || [] };
        });
        setGraphMeta(data.meta || null);
        graphFilteredRef.current = !showAll;
        if (!showAll && data.meta?.matches === 0) {
          setGraphSearchError("No matches found. Try different keywords, or clear the box and click Filter to show everyone.");
        }
      } else {
        setGraphSearchError("Filter request failed. Is the backend running on port 8000?");
      }
    } catch (err) {
      if (err.name === "AbortError") {
        setGraphSearchError("Request timed out. Loading 58k+ candidates can take up to 3 minutes.");
      } else {
        setGraphSearchError("Could not reach backend. Start it with: venv\\Scripts\\python.exe -m src.main");
      }
    } finally {
      setIsGraphSearching(false);
    }
  };

  const startPoolIngest = async () => {
    setIsPoolIngesting(true);
    try {
      const res = await fetch(`${API_BASE}/api/pool/ingest`, { method: "POST" });
      if (!res.ok) {
        const err = await res.json().catch(() => ({}));
        alert(err.detail || "Failed to start pool ingestion");
        setIsPoolIngesting(false);
      }
    } catch (err) {
      alert("API offline — cannot ingest pool");
      setIsPoolIngesting(false);
    }
  };
  const svgRef = useRef(null);
  const fileInputRef = useRef(null);

  // Fetch Candidates, Graph, and Model Lists from FastAPI
  const fetchData = async () => {
    if (document.hidden) return;
    try {
      const candidatesRes = await fetch(`${API_BASE}/api/candidates?limit=50`);
      if (candidatesRes.ok) {
        const data = await candidatesRes.json();
        setCandidates(data);
        if (activeCandidate) {
          const updatedCand = data.find(c => c.id === activeCandidate.id);
          if (updatedCand) setActiveCandidate(updatedCand);
        }
      }
      
      setApiOnline(true);
      if (challengeResults.length === 0) {
        fetchChallengeResults();
      }
    } catch (err) {
      console.error("FastAPI backend offline:", err);
      setApiOnline(false);
    }
  };

  // Fetch available models
  const fetchModels = async () => {
    try {
      const res = await fetch(`${API_BASE}/api/models`);
      if (res.ok) {
        const data = await res.json();
        setAvailableModels(data.models || []);
        setSelectedModel(data.active || "gemma4:latest");
      }
    } catch (err) {
      console.warn("Ollama offline or backend loading, model query bypassed.");
    }
  };

  // Initial load — no aggressive background polling
  useEffect(() => {
    fetchData();
    fetchModels();
    fetchPoolStats();
    fetchChallengeResults();
    
    const checkInitialStatus = async () => {
      try {
        const res = await fetch(`${API_BASE}/api/challenge/status`);
        if (res.ok) {
          const data = await res.json();
          if (data.status === "running") {
            setChallengeStatus("running");
            setChallengeLogs(data.logs);
            setChallengeElapsed(data.elapsed);
            setIsPollingChallenge(true);
          }
        }
      } catch (err) {
        console.error("Error checking background challenge status:", err);
      }
    };
    checkInitialStatus();
    
    // Slow heartbeat only while tab is visible (60s)
    const interval = setInterval(() => {
      if (!document.hidden) fetchData();
    }, 60000);

    const onVisible = () => {
      if (!document.hidden) fetchData();
    };
    document.addEventListener("visibilitychange", onVisible);

    return () => {
      clearInterval(interval);
      document.removeEventListener("visibilitychange", onVisible);
    };
  }, []);

  // Pool stats only while ingestion is running
  useEffect(() => {
    if (poolStats.ingest_status !== "running") return;
    const t = setInterval(fetchPoolStats, 8000);
    return () => clearInterval(t);
  }, [poolStats.ingest_status]);

  // Measure graph container when tab is active (fixes tiny corner cluster)
  useEffect(() => {
    if (activeTab !== "graph" || !graphContainerRef.current) return;
    const measure = () => {
      const el = graphContainerRef.current;
      if (!el) return;
      const w = el.clientWidth;
      const h = el.clientHeight;
      if (w > 50 && h > 50) setGraphSize({ width: w, height: h });
    };
    measure();
    const ro = new ResizeObserver(measure);
    ro.observe(graphContainerRef.current);
    return () => ro.disconnect();
  }, [activeTab]);

  // Do NOT auto-load 58k graph — user clicks Filter when ready (saves RAM/CPU)
  const handleModelChange = async (e) => {
    const targetModel = e.target.value;
    setSelectedModel(targetModel);
    try {
      await fetch(`${API_BASE}/api/models/select`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ model: targetModel })
      });
    } catch (err) {
      alert("Failed to switch active model: API connection error.");
    }
  };

  // Gmail sync triggers
  const handleGmailSync = async () => {
    setIsGmailSyncing(true);
    try {
      const res = await fetch(`${API_BASE}/api/gmail/sync`, { method: "POST" });
      if (res.ok) {
        const data = await res.json();
        alert(data.message);
        fetchData();
      }
    } catch (err) {
      alert("Gmail synchronization failed: API connection error.");
    } finally {
      setIsGmailSyncing(false);
    }
  };

  // Fetch challenge submission results
  const fetchChallengeResults = async () => {
    try {
      const res = await fetch(`${API_BASE}/api/challenge/results`);
      if (res.ok) {
        const data = await res.json();
        if (data.status === "success") {
          setChallengeResults(data.rows || []);
          setValidationErrors(data.validation_errors || []);
          setChallengeAudit(data.audit || {
            honeypots_count: 0,
            consulting_count: 0,
            honeypots_in_top100_count: 0,
            scanned_count: 0,
          });
        }
      }
    } catch (err) {
      console.error("Error fetching challenge results:", err);
    }
  };

  // Start challenge run background process
  const startChallengeRun = async () => {
    setChallengeStatus("running");
    setChallengeLogs("Initiating pipeline execution...\n");
    setChallengeResults([]);
    setValidationErrors([]);
    setIsPollingChallenge(true);
    try {
      const res = await fetch(`${API_BASE}/api/challenge/run`, { method: "POST" });
      if (!res.ok) {
        const errData = await res.json();
        setChallengeStatus("failed");
        setChallengeLogs(prev => prev + `[ERROR] Failed to start: ${errData.detail || "Server error"}\n`);
        setIsPollingChallenge(false);
      }
    } catch (err) {
      setChallengeStatus("failed");
      setChallengeLogs(prev => prev + `[ERROR] Network error: ${err.message}\n`);
      setIsPollingChallenge(false);
    }
  };

  // Polling hook for background challenge task
  useEffect(() => {
    let timer;
    if (isPollingChallenge) {
      const pollStatus = async () => {
        try {
          const res = await fetch(`${API_BASE}/api/challenge/status`);
          if (res.ok) {
            const data = await res.json();
            setChallengeStatus(data.status);
            setChallengeLogs(data.logs);
            setChallengeElapsed(data.elapsed);
            if (data.status === "completed" || data.status === "failed") {
              setIsPollingChallenge(false);
              if (data.status === "completed") {
                fetchChallengeResults();
              }
            }
          }
        } catch (err) {
          console.error("Error polling challenge status:", err);
        }
      };
      pollStatus();
      timer = setInterval(pollStatus, 1500);
    }
    return () => {
      if (timer) clearInterval(timer);
    };
  }, [isPollingChallenge]);

  // Toggle Reviewed status inside SQLite
  const handleReviewToggle = async (candidateId, isChecked) => {
    try {
      const res = await fetch(`${API_BASE}/api/candidates/${candidateId}/review`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ reviewed: isChecked })
      });
      if (res.ok) {
        // Optimistically update candidate review state locally
        setCandidates(prev => prev.map(c => 
          c.id === candidateId ? { ...c, reviewed: isChecked ? 1 : 0, reviewed_at: isChecked ? "Just Now" : null } : c
        ));
        if (activeCandidate && activeCandidate.id === candidateId) {
          setActiveCandidate(prev => ({
            ...prev,
            reviewed: isChecked ? 1 : 0,
            reviewed_at: isChecked ? "Just Now" : null
          }));
        }
        // Force graph nodes redraw
        fetchData();
      }
    } catch (err) {
      alert("Failed to save review status: API connection error.");
    }
  };

  // File dropzone uploader helpers
  const handleDragOver = (e) => {
    e.preventDefault();
    setIsDragging(true);
  };

  const handleDragLeave = () => {
    setIsDragging(false);
  };

  const handleDrop = (e) => {
    e.preventDefault();
    setIsDragging(false);
    const files = Array.from(e.dataTransfer.files);
    uploadFiles(files);
  };

  const selectFiles = () => {
    fileInputRef.current.click();
  };

  const handleFileChange = (e) => {
    const files = Array.from(e.target.files);
    uploadFiles(files);
  };

  const uploadFiles = async (files) => {
    const pdfs = files.filter(f => f.name.toLowerCase().endsWith(".pdf"));
    if (pdfs.length === 0) {
      alert("Please upload PDF files only.");
      return;
    }

    const newUploads = pdfs.map(f => ({ name: f.name, status: "parsing", error: null }));
    setUploadingFiles(prev => [...prev, ...newUploads]);

    for (const pdf of pdfs) {
      const formData = new FormData();
      formData.append("file", pdf);

      try {
        const res = await fetch(`${API_BASE}/api/upload`, {
          method: "POST",
          body: formData
        });

        if (res.ok) {
          setUploadingFiles(prev => prev.filter(item => item.name !== pdf.name));
          fetchData();
        } else {
          const errData = await res.json().catch(() => ({}));
          const errorMsg = errData.detail || "Ingestion failed";
          setUploadingFiles(prev => prev.map(item => 
            item.name === pdf.name ? { ...item, status: "error", error: errorMsg } : item
          ));
        }
      } catch (err) {
        setUploadingFiles(prev => prev.map(item => 
          item.name === pdf.name ? { ...item, status: "error", error: "Connection error" } : item
        ));
      }
    }
  };

  // Submit Search logic
  const handleSearchSubmit = async (e) => {
    e.preventDefault();
    if (!searchQuery.trim()) return;

    setIsSearching(true);
    setSearchTrace(["Initiating search orchestration..."]);
    setSearchBlueprint(null);
    setSearchResults([]);

    try {
      const res = await fetch(`${API_BASE}/api/search`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ query: searchQuery })
      });

      if (res.ok) {
        const data = await res.json();
        setSearchBlueprint(data.blueprint);
        setSearchResults(data.detailed_shortlist);
        setSearchTrace(data.trace || []);
        if (data.graph) {
          setGraphData(data.graph);
          setGraphMeta({
            pool_size: data.pool_size,
            matches: data.detailed_shortlist?.length || 0,
            query: searchQuery,
            roles: data.blueprint?.roles,
            skills: data.blueprint?.skills,
          });
        }
      } else {
        setSearchTrace(prev => [...prev, "Error: Request failed at backend engine."]);
      }
    } catch (err) {
      setSearchTrace(prev => [...prev, "Error: Connection timed out or backend offline."]);
    } finally {
      setIsSearching(false);
    }
  };

  // Reset database triggers
  const handleResetSystem = async () => {
    if (!confirm("Are you sure you want to delete all candidates and wipe the graph database?")) return;
    try {
      const res = await fetch(`${API_BASE}/api/reset`, { method: "POST" });
      if (res.ok) {
        setSearchBlueprint(null);
        setSearchResults([]);
        setSearchTrace([]);
        setSearchQuery("");
        setActiveCandidate(null);
        setDrawerOpen(false);
        // Reset challenge states
        setChallengeStatus("idle");
        setChallengeLogs("");
        setChallengeElapsed(0.0);
        setChallengeResults([]);
        setChallengeAudit({
          honeypots_count: 0,
          consulting_count: 0,
          honeypots_in_top100_count: 0,
          scanned_count: 0,
        });
        setValidationErrors([]);
        fetchData();
      }
    } catch (err) {
      alert("Failed to reset system: API offline.");
    }
  };

  // Helper to open the Candidate Drawer
  const openCandidateDrawer = async (candidateId) => {
    let cand = candidates.find(c => c.id === candidateId);
    if (!cand) {
      try {
        const res = await fetch(`${API_BASE}/api/candidates/${candidateId}`);
        if (res.ok) cand = await res.json();
      } catch (err) {
        console.error("Could not load candidate:", err);
      }
    }
    if (cand) {
      setActiveCandidate(cand);
      setDrawerTab("matrix");
      setDrawerOpen(true);
    }
  };

  // ----------------------------------------------------
  // D3 FORCE GRAPH LAYOUT ENGINE WITH ALPHA COOLING (NO JITTER)
  // ----------------------------------------------------
  useEffect(() => {
    if (activeTab !== "graph" || !svgRef.current) return;
    
    d3.select(svgRef.current).selectAll("*").remove();

    const svgElement = d3.select(svgRef.current);
    const width = graphSize.width;
    const height = graphSize.height;

    svgElement
      .attr("width", width)
      .attr("height", height)
      .attr("viewBox", `0 0 ${width} ${height}`);

    const nodes = graphData.nodes.map(d => ({ ...d }));
    const links = graphData.links.map(d => ({ ...d }));

    if (nodes.length === 0) {
      svgElement.append("text")
        .attr("x", width / 2)
        .attr("y", height / 2 - 30)
        .attr("text-anchor", "middle")
        .attr("fill", "#64748b")
        .style("font-size", "0.9rem")
        .text(isGraphSearching
          ? "Loading candidate overview..."
          : poolStatsRef.current.verified_in_db > 500
            ? "Click Filter Graph (empty = everyone) or type skills to filter"
            : "Load the 100k candidate pool first (Database tab)");
      if (poolStatsRef.current.total_scanned > 0 && !isGraphSearching) {
        svgElement.append("text")
          .attr("x", width / 2)
          .attr("y", height / 2)
          .attr("text-anchor", "middle")
          .attr("fill", "#475569")
          .style("font-size", "0.75rem")
          .text(`${poolStatsRef.current.total_scanned.toLocaleString()} scanned · ${poolStatsRef.current.fake_removed.toLocaleString()} fake removed · ${poolStatsRef.current.verified_in_db.toLocaleString()} verified`);
      }
      if (graphSearchError) {
        svgElement.append("text")
          .attr("x", width / 2)
          .attr("y", height / 2 + 30)
          .attr("text-anchor", "middle")
          .attr("fill", "#ef4444")
          .style("font-size", "0.75rem")
          .text(graphSearchError);
      }
      return;
    }

    const zoomGroup = svgElement.append("g");
    const zoomBehavior = d3.zoom()
      .scaleExtent([0.01, 20])
      .on("zoom", (event) => {
        zoomGroup.attr("transform", event.transform);
      });
    svgElement.call(zoomBehavior);

    const isMassMode = graphMeta?.mode === "mass" || (nodes.length > 500 && links.length === 0);

    function fitGraphToView() {
      try {
        const bounds = zoomGroup.node().getBBox();
        if (!bounds.width || !bounds.height) return;
        const pad = isMassMode ? 10 : 40;
        const scale = Math.min(
          isMassMode ? 20 : 8,
          Math.max(isMassMode ? 0.01 : 0.05, 0.9 / Math.max((bounds.width + pad) / width, (bounds.height + pad) / height))
        );
        const tx = width / 2 - scale * (bounds.x + bounds.width / 2);
        const ty = height / 2 - scale * (bounds.y + bounds.height / 2);
        svgElement.transition().duration(600).call(
          zoomBehavior.transform,
          d3.zoomIdentity.translate(tx, ty).scale(scale)
        );
      } catch (e) {
        /* getBBox can fail if empty */
      }
    }

    // ---- MASS MODE: all 58k+ candidates as a galaxy (no force sim) ----
    if (isMassMode) {
      const golden = Math.PI * (3 - Math.sqrt(5));
      const n = nodes.length;
      const maxR = Math.min(width, height) * 0.48;
      const scale = maxR / Math.sqrt(Math.max(n, 1));
      nodes.forEach((d, i) => {
        const r = Math.sqrt(i + 1) * scale;
        const theta = i * golden;
        d.x = width / 2 + r * Math.cos(theta);
        d.y = height / 2 + r * Math.sin(theta);
      });

      zoomGroup.append("g")
        .attr("class", "nodes-layer-mass")
        .selectAll("circle")
        .data(nodes)
        .enter()
        .append("circle")
        .attr("cx", d => d.x)
        .attr("cy", d => d.y)
        .attr("r", 2.2)
        .attr("fill", d => (d.reviewed ? "#10b981" : "#a855f7"))
        .attr("opacity", 0.9)
        .style("cursor", "pointer")
        .on("click", (event, d) => openCandidateDrawer(d.id))
        .append("title")
        .text(d => d.label || d.id);

      window.zoomIn = () => svgElement.transition().call(zoomBehavior.scaleBy, 1.4);
      window.zoomOut = () => svgElement.transition().call(zoomBehavior.scaleBy, 0.7);
      window.zoomReset = fitGraphToView;
      fitGraphToView();
      return;
    }

    // ---- FILTERED MODE: skill spiderweb with force layout ----
    const nodeCount = nodes.length;
    const linkDist = nodeCount > 80 ? 70 : 100;
    const charge = nodeCount > 80 ? -120 : -240;

    const simulation = d3.forceSimulation(nodes)
      .force("link", d3.forceLink(links).id(d => d.id).distance(linkDist))
      .force("charge", d3.forceManyBody().strength(charge))
      .force("center", d3.forceCenter(width / 2, height / 2))
      .force("collide", d3.forceCollide().radius(d => d.type === "candidate" ? 28 : 18))
      .alphaDecay(0.03)
      .alphaMin(0.001);

    const link = zoomGroup.append("g")
      .attr("class", "links-layer")
      .selectAll("line")
      .data(links)
      .enter().append("line")
      .attr("class", d => `edge-line ${d.relation}`);

    const node = zoomGroup.append("g")
      .attr("class", "nodes-layer")
      .selectAll("g")
      .data(nodes)
      .enter().append("g")
      .attr("class", d => `node-g ${d.type} ${d.reviewed ? "reviewed-node" : ""}`)
      .call(d3.drag()
        .on("start", dragstarted)
        .on("drag", dragged)
        .on("end", dragended)
      )
      .on("click", (event, d) => {
        if (d.type === "candidate") openCandidateDrawer(d.id);
      });

    node.append("circle")
      .attr("class", d => {
        let classes = `node-circle ${d.type}`;
        if (d.reviewed) classes += " reviewed-node";
        return classes;
      })
      .attr("r", d => d.type === "candidate" ? 10 : 6);

    node.append("text")
      .attr("class", "node-text")
      .attr("dx", 12)
      .attr("dy", ".35em")
      .text(d => d.label?.length > 22 ? d.label.slice(0, 20) + "…" : d.label);

    node.on("mouseenter", (event, d) => {
      const connectedNodeIds = new Set([d.id]);
      links.forEach(l => {
        const sid = typeof l.source === "object" ? l.source.id : l.source;
        const tid = typeof l.target === "object" ? l.target.id : l.target;
        if (sid === d.id) connectedNodeIds.add(tid);
        if (tid === d.id) connectedNodeIds.add(sid);
      });
      node.classed("highlighted", n => n.id === d.id);
      node.classed("dimmed", n => !connectedNodeIds.has(n.id));
      link.classed("highlighted", l => {
        const sid = typeof l.source === "object" ? l.source.id : l.source;
        const tid = typeof l.target === "object" ? l.target.id : l.target;
        return sid === d.id || tid === d.id;
      });
      link.classed("dimmed", l => {
        const sid = typeof l.source === "object" ? l.source.id : l.source;
        const tid = typeof l.target === "object" ? l.target.id : l.target;
        return sid !== d.id && tid !== d.id;
      });
    });

    node.on("mouseleave", () => {
      node.classed("highlighted", false);
      node.classed("dimmed", false);
      link.classed("highlighted", false);
      link.classed("dimmed", false);
    });

    simulation.on("tick", () => {
      link
        .attr("x1", d => d.source.x)
        .attr("y1", d => d.source.y)
        .attr("x2", d => d.target.x)
        .attr("y2", d => d.target.y);
      node.attr("transform", d => `translate(${d.x}, ${d.y})`);
    });

    simulation.on("end", fitGraphToView);

    function dragstarted(event, d) {
      if (!event.active) simulation.alphaTarget(0.3).restart();
      d.fx = d.x;
      d.fy = d.y;
    }
    function dragged(event, d) {
      d.fx = event.x;
      d.fy = event.y;
    }
    function dragended(event, d) {
      if (!event.active) simulation.alphaTarget(0);
      d.fx = null;
      d.fy = null;
    }

    window.zoomIn = () => svgElement.transition().call(zoomBehavior.scaleBy, 1.3);
    window.zoomOut = () => svgElement.transition().call(zoomBehavior.scaleBy, 0.7);
    window.zoomReset = fitGraphToView;

    return () => simulation.stop();
  }, [graphData, activeTab, graphSize, isGraphSearching, graphSearchError, graphMeta]);

  return (
    <div className="dashboard-container">
      
      {/* 1. Header Section */}
      <header className="dashboard-header">
        <div className="logo-section">
          <h1>Skill Spiderweb RAG</h1>
          <p>Candidate Discovery & Relation Mapping Platform</p>
        </div>
        
        <div className="status-badges">
          {/* Active Model Selector */}
          <div className="model-dropdown-container">
            <label htmlFor="model-select">LLM Engine:</label>
            <select 
              id="model-select" 
              className="select-dropdown" 
              value={selectedModel}
              onChange={handleModelChange}
            >
              {availableModels.length > 0 ? (
                availableModels.map((model, idx) => (
                  <option key={idx} value={model}>{model}</option>
                ))
              ) : (
                <option value="gemma4:latest">gemma4:latest (offline)</option>
              )}
            </select>
          </div>

          <button 
            className="btn btn-secondary btn-small" 
            onClick={handleGmailSync} 
            disabled={isGmailSyncing}
          >
            {isGmailSyncing ? "Syncing Inbox..." : "Sync Gmail Inbox 📥"}
          </button>

          <div className={`badge ${apiOnline ? "online" : "offline"}`}>
            API Engine: {apiOnline ? "ONLINE" : "OFFLINE"}
          </div>
        </div>
      </header>

      {/* 2. Top-level Navigation Tabs */}
      <nav className="tab-navigation">
        <button 
          className={`tab-button ${activeTab === "search" ? "active" : ""}`}
          onClick={() => setActiveTab("search")}
        >
          🔍 AI Recruiter Console
        </button>
        <button 
          className={`tab-button ${activeTab === "graph" ? "active" : ""}`}
          onClick={() => setActiveTab("graph")}
        >
          🕸️ Skill Spiderweb Graph
        </button>
        <button 
          className={`tab-button ${activeTab === "database" ? "active" : ""}`}
          onClick={() => setActiveTab("database")}
        >
          📂 Database & Ingestion Monitor
        </button>
        <button 
          className={`tab-button ${activeTab === "challenge" ? "active" : ""}`}
          onClick={() => setActiveTab("challenge")}
        >
          🏆 Hackathon Arena
        </button>
      </nav>

      {/* 3. Conditional Tab Layout Content */}
      <div className="tab-view-content">
        
        {/* TAB 1: AI SEARCH CONSOLE */}
        {activeTab === "search" && (
          <div className="recruiter-console-grid">
            {/* Left: Search input & Agent logs */}
            <div className="left-panel">
              <section className="panel-card">
                <h2>Semantic Search Matching</h2>
                <p style={{ fontSize: "0.75rem", color: "var(--text-secondary)", marginTop: "-0.5rem" }}>
                  Input a messy job description or qualitative role query.
                </p>
                <form onSubmit={handleSearchSubmit} className="search-form">
                  <input
                    type="text"
                    placeholder="e.g., ninja app master who builds pretty mobile screens"
                    value={searchQuery}
                    onChange={(e) => setSearchQuery(e.target.value)}
                    className="search-input"
                    disabled={isSearching}
                  />
                  <button type="submit" className="btn" disabled={isSearching}>
                    {isSearching ? "Searching..." : "Search"}
                  </button>
                </form>
                
                {searchBlueprint && (
                  <div>
                    <h4 style={{ fontSize: "0.7rem", color: "var(--text-muted)", textTransform: "uppercase", marginBottom: "0.25rem" }}>
                      Extracted Target Roles & Skills
                    </h4>
                    <div className="blueprint-tags">
                      {searchBlueprint.roles.map((r, i) => (
                        <span key={i} className="blueprint-tag role">{r}</span>
                      ))}
                      {searchBlueprint.skills.map((s, i) => (
                        <span key={i} className="blueprint-tag skill">{s}</span>
                      ))}
                    </div>
                  </div>
                )}
              </section>

              <section className="panel-card" style={{ flex: 1 }}>
                <h2>AI Agent Reasoning Trace</h2>
                <div className="trace-console">
                  {searchTrace.length === 0 ? (
                    <div style={{ color: "var(--text-muted)" }}>Search query logs will print here...</div>
                  ) : (
                    searchTrace.map((line, idx) => {
                      let className = "trace-line";
                      if (line.includes("complete") || line.includes("Found")) className += " success";
                      if (line.includes("Warning") || line.includes("error")) className += " warning";
                      return (
                        <div key={idx} className={className}>
                          &gt; {line}
                        </div>
                      );
                    })
                  )}
                </div>
              </section>
            </div>

            {/* Right: Matches Shortlist cards */}
            <section className="panel-card" style={{ flex: 1 }}>
              <div className="results-panel-wrapper">
                <h2>
                  Ranked Discovery Output
                  <span style={{ fontSize: "0.8rem", color: "var(--text-muted)" }}>
                    {searchResults.length} candidates matches
                  </span>
                </h2>
                
                <div className="results-grid">
                  {searchResults.length === 0 ? (
                    <div className="empty-state" style={{ gridColumn: "1 / -1", padding: "6rem 1rem" }}>
                      <div className="empty-state-icon">🔍</div>
                      <p>No candidates found matching the query criteria.</p>
                      <p style={{ fontSize: "0.75rem", color: "var(--text-muted)" }}>
                        {poolStats.verified_in_db === 0 
                          ? "Load the 100k candidate pool in the Database tab, then search here."
                          : "Type a query on the left to filter from the verified candidate pool."}
                      </p>
                    </div>
                  ) : (
                    searchResults.map((cand, idx) => {
                      return (
                        <div 
                          key={idx} 
                          className="result-candidate-card"
                          onClick={() => openCandidateDrawer(cand.candidate_id)}
                        >
                          <div className="result-header">
                            <div className="candidate-name-wrapper">
                              <h3>
                                {cand.name || cand.candidate_id}
                                {cand.reviewed === 1 && (
                                  <span className="reviewed-text-tag">Reviewed</span>
                                )}
                              </h3>
                              <p>{cand.email || "unknown@domain.com"}</p>
                            </div>
                            <div className="score-badge">
                              {cand.score} pts
                            </div>
                          </div>

                          <div className="candidate-details-section">
                            {cand.matched_roles.length > 0 && (
                              <div>
                                <div className="detail-label">Matched Roles</div>
                                <div className="roles-matched">
                                  {cand.matched_roles.map((r, i) => (
                                    <span key={i} className="match-pill">
                                      {r.title} ({formatYears(r.years)} yrs)
                                    </span>
                                  ))}
                                </div>
                              </div>
                            )}

                            {cand.matched_skills.length > 0 && (
                              <div style={{ marginTop: "4px" }}>
                                <div className="detail-label">Matched Tech Skills</div>
                                <div className="skills-matched">
                                  {cand.matched_skills.map((s, i) => (
                                    <span key={i} className="match-pill">{s}</span>
                                  ))}
                                </div>
                              </div>
                            )}
                          </div>
                        </div>
                      );
                    })
                  )}
                </div>
              </div>
            </section>
          </div>
        )}

        {/* TAB 2: SPIDERWEB KNOWLEDGE GRAPH */}
        {activeTab === "graph" && (
          <div className="full-graph-card">
            <div style={{ padding: "0.75rem 1rem", display: "flex", gap: "0.75rem", alignItems: "center", flexWrap: "wrap", borderBottom: "1px solid var(--border-color)", flexShrink: 0 }}>
              <form
                onSubmit={(e) => { e.preventDefault(); fetchGraphByQuery(graphQuery); }}
                style={{ display: "flex", gap: "0.5rem", flex: 1, minWidth: "280px" }}
              >
                <input
                  type="text"
                  placeholder="Filter by skills/roles — leave empty or type 'all' to show everyone"
                  value={graphQuery}
                  onChange={(e) => setGraphQuery(e.target.value)}
                  className="search-input"
                  style={{ flex: 1 }}
                  disabled={isGraphSearching}
                />
                <button type="submit" className="btn" disabled={isGraphSearching}>
                  {isGraphSearching ? "Filtering..." : "Filter Graph"}
                </button>
              </form>
              <div style={{ fontSize: "0.72rem", color: "var(--text-secondary)", whiteSpace: "nowrap" }}>
                {poolStats.total_scanned > 0 ? (
                  <>
                    <strong style={{ color: "var(--text-primary)" }}>{poolStats.total_scanned.toLocaleString()}</strong> scanned ·{" "}
                    <strong style={{ color: "#ef4444" }}>{poolStats.fake_removed.toLocaleString()}</strong> fake removed ·{" "}
                    <strong style={{ color: "#10b981" }}>{poolStats.verified_in_db.toLocaleString()}</strong> verified
                  </>
                ) : (
                  <span>{poolStats.verified_in_db.toLocaleString()} candidates in pool</span>
                )}
              </div>
              {graphMeta && (
                <div style={{ fontSize: "0.72rem", color: "var(--color-accent)" }}>
                  {graphMeta.mode === "mass"
                    ? (graphMeta.sampled
                      ? `Overview: ${graphMeta.displayed?.toLocaleString()} dots representing ${graphMeta.matches?.toLocaleString()} verified (zoom in · filter to narrow)`
                      : `Showing all ${graphMeta.matches?.toLocaleString()} verified candidates`)
                    : graphMeta.query
                      ? `Filtered: ${graphMeta.matches?.toLocaleString()} matches · ${graphData.nodes.filter(n => n.type === "candidate").length} on graph`
                      : null}
                </div>
              )}
              {graphSearchError && (
                <div style={{ fontSize: "0.72rem", color: "#ef4444", width: "100%" }}>{graphSearchError}</div>
              )}
            </div>
            <div className="graph-container" ref={graphContainerRef}>
              <svg ref={svgRef} className="graph-svg" />
              
              {/* Zoom Buttons */}
              <div className="graph-controls">
                <button className="control-btn" onClick={() => window.zoomIn && window.zoomIn()}>+</button>
                <button className="control-btn" onClick={() => window.zoomOut && window.zoomOut()}>-</button>
                <button className="control-btn" onClick={() => window.zoomReset && window.zoomReset()}>⟲</button>
              </div>

              {/* Legend */}
              <div className="graph-legend">
                <div className="legend-item">
                  <div className="legend-circle candidate" />
                  <span>Candidate (Unreviewed)</span>
                </div>
                <div className="legend-item">
                  <div className="legend-circle candidate reviewed-node" />
                  <span style={{ color: "#10b981", fontWeight: 500 }}>Candidate (Reviewed)</span>
                </div>
                <div className="legend-item">
                  <div className="legend-circle role" />
                  <span>Professional Role</span>
                </div>
                <div className="legend-item">
                  <div className="legend-circle skill" />
                  <span>Technical Skill</span>
                </div>
              </div>
            </div>
          </div>
        )}

        {/* TAB 3: DATABASE & INGESTION MONITOR */}
        {activeTab === "database" && (
          <div className="ingestion-db-grid">
            
            {/* Left Column: Upload Panel + Watchdog status */}
            <div className="left-panel">
              <section className="panel-card">
                <h2>Resume Uploader</h2>
                <div 
                  className={`dropzone ${isDragging ? "active" : ""}`}
                  onDragOver={handleDragOver}
                  onDragLeave={handleDragLeave}
                  onDrop={handleDrop}
                  onClick={selectFiles}
                >
                  <input 
                    type="file" 
                    ref={fileInputRef} 
                    onChange={handleFileChange} 
                    multiple 
                    accept=".pdf" 
                    style={{ display: "none" }} 
                  />
                  <div className="dropzone-icon">📥</div>
                  <div className="dropzone-text">Drag & Drop Resume PDFs</div>
                  <div className="dropzone-subtext">or click to browse local files</div>
                </div>
                
                {uploadingFiles.length > 0 && (
                  <div className="upload-progress-list">
                    {uploadingFiles.map((file, idx) => (
                      <div key={idx} className="progress-item" style={{ display: "flex", flexDirection: "column", gap: "0.25rem", alignItems: "flex-start" }}>
                        <div style={{ display: "flex", justifyContent: "space-between", width: "100%", alignItems: "center" }}>
                          <span style={{ fontSize: "0.75rem", fontWeight: 500 }}>{file.name}</span>
                          {file.status === "parsing" ? (
                            <div className="progress-spinner" />
                          ) : (
                            <span style={{ color: "var(--color-accent)", fontSize: "0.7rem", fontWeight: 600 }}>Blocked</span>
                          )}
                        </div>
                        {file.status === "error" && file.error && (
                          <div style={{ color: "#ef4444", fontSize: "0.65rem", lineHeight: 1.3, background: "rgba(239, 68, 68, 0.08)", padding: "0.25rem 0.4rem", borderRadius: "4px", width: "100%" }}>
                            ⚠️ {file.error}
                          </div>
                        )}
                      </div>
                    ))}
                  </div>
                )}
              </section>

              {/* Watchdog local folder watcher */}
              <section className="panel-card">
                <div className="watchdog-panel">
                  <div className="watchdog-header">
                    <h3 style={{ fontSize: "0.85rem", fontWeight: 600 }}>Directory Watchdog Monitor</h3>
                    <div className="watchdog-status-text">
                      <div className="pulse-dot" />
                      ACTIVE
                    </div>
                  </div>
                  <p style={{ fontSize: "0.7rem", color: "var(--text-secondary)" }}>
                    Adding any resume PDF to the directory below automatically registers them.
                  </p>
                  <div className="watchdog-path">data/watch_folder/</div>
                  
                  <div style={{ fontSize: "0.75rem", fontWeight: 600, color: "var(--text-primary)", marginTop: "0.25rem" }}>
                    Auto-Ingested Files:
                  </div>
                  <div className="watchdog-file-list">
                    {candidates.filter(c => c.id.startsWith("cand_") && c.id.length === 15).length === 0 ? (
                      <div style={{ fontSize: "0.7rem", color: "var(--text-muted)", fontStyle: "italic" }}>
                        No files auto-ingested yet. Try clicking 'Sync Gmail' to drop files here.
                      </div>
                    ) : (
                      candidates
                        .filter(c => c.id.startsWith("cand_") && c.id.length === 15)
                        .map((c, i) => (
                          <div key={i} className="watchdog-file-item">
                            📄 {c.id.replace("cand_", "email_")}.pdf (Parsed candidate: {c.name})
                          </div>
                        ))
                    )}
                  </div>
                </div>
              </section>

              <section className="panel-card" style={{ padding: "0.75rem 1.25rem" }}>
                <h3 style={{ fontSize: "0.85rem", fontWeight: 600, marginBottom: "0.5rem" }}>100k Candidate Pool</h3>
                <p style={{ fontSize: "0.7rem", color: "var(--text-secondary)", marginBottom: "0.75rem" }}>
                  Loads all candidates from candidates.jsonl. Fake resumes (honeypots, consulting-only, invalid profiles) are automatically removed.
                </p>
                {poolStats.total_scanned > 0 && (
                  <div style={{ fontSize: "0.72rem", marginBottom: "0.75rem", lineHeight: 1.6 }}>
                    <div>Scanned: <strong>{poolStats.total_scanned.toLocaleString()}</strong></div>
                    <div>Fake removed: <strong style={{ color: "#ef4444" }}>{poolStats.fake_removed.toLocaleString()}</strong></div>
                    <div>Verified in DB: <strong style={{ color: "#10b981" }}>{poolStats.verified_in_db.toLocaleString()}</strong></div>
                  </div>
                )}
                <button
                  className="btn"
                  onClick={startPoolIngest}
                  disabled={isPoolIngesting || poolStats.ingest_status === "running"}
                  style={{ width: "100%", marginBottom: "0.5rem" }}
                >
                  {isPoolIngesting || poolStats.ingest_status === "running"
                    ? "Ingesting 100k Pool..."
                    : poolStats.verified_in_db > 1000
                      ? "Re-ingest 100k Pool"
                      : "Load 100k Candidate Pool"}
                </button>
                {poolStats.ingest_logs && (
                  <pre style={{ fontSize: "0.65rem", maxHeight: "120px", overflow: "auto", background: "rgba(0,0,0,0.3)", padding: "0.5rem", borderRadius: "4px", color: "var(--text-muted)" }}>
                    {poolStats.ingest_logs.slice(-800)}
                  </pre>
                )}
              </section>

              <section className="panel-card" style={{ padding: "0.75rem 1.25rem" }}>
                <button className="btn btn-secondary" onClick={handleResetSystem} style={{ width: "100%" }}>
                  Wipe Graph SQL Database
                </button>
              </section>
            </div>

            {/* Right Column: SQL DB Viewer Table */}
            <section className="panel-card" style={{ flex: 1 }}>
              <h2>SQL Database Records Viewer</h2>
              <p style={{ fontSize: "0.75rem", color: "var(--text-secondary)", marginTop: "-0.5rem" }}>
                Active SQLite database representation of candidates and review states.
              </p>
              
              <div className="db-table-wrapper">
                {candidates.length === 0 ? (
                  <div className="empty-state" style={{ padding: "8rem 1rem" }}>
                    No candidate records found in SQL database.
                  </div>
                ) : (
                  <table className="candidate-table">
                    <thead>
                      <tr>
                        <th>Candidate Profile</th>
                        <th>Contact Email</th>
                        <th>Review Status</th>
                        <th style={{ textAlign: "right" }}>Actions</th>
                      </tr>
                    </thead>
                    <tbody>
                      {candidates.map((cand, idx) => (
                        <tr key={idx}>
                          <td className="table-name-cell">
                            {cand.name}
                            {cand.reviewed === 1 && (
                              <span className="reviewed-badge" style={{ marginLeft: "6px" }}>✓</span>
                            )}
                          </td>
                          <td>{cand.email}</td>
                          <td>
                            <label className="switch-label">
                              <input 
                                type="checkbox"
                                checked={cand.reviewed === 1}
                                onChange={(e) => handleReviewToggle(cand.id, e.target.checked)}
                              />
                              <span className="switch-slider" />
                            </label>
                          </td>
                          <td style={{ textAlign: "right" }}>
                            <button 
                              className="btn btn-secondary btn-small"
                              onClick={() => openCandidateDrawer(cand.id)}
                            >
                              Open Profile 👤
                            </button>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                )}
              </div>
            </section>

          </div>
        )}

        {activeTab === "challenge" && (
          <div className="challenge-arena-layout">
            
            {/* Left Sidebar: Orchestration timing, visual stepper, and simplified JD metadata */}
            <div className="challenge-sidebar">
              
              {/* Timing Controls Card */}
              <section className="panel-card minimal-card">
                <div className="card-header-minimal">
                  <h3>Pipeline Execution</h3>
                  <span className={`status-label-minimal ${challengeStatus}`}>
                    {challengeStatus === "running" ? "Running" : challengeStatus === "completed" ? "Success" : challengeStatus === "failed" ? "Failed" : "Idle"}
                  </span>
                </div>

                <div className="execution-controls-row">
                  <button 
                    className={`btn-minimal ${challengeStatus === "running" ? "running" : ""}`}
                    onClick={startChallengeRun} 
                    disabled={challengeStatus === "running"}
                  >
                    {challengeStatus === "running" ? "Processing..." : "Run Ranker Engine"}
                  </button>
                  
                  {challengeElapsed > 0 && (
                    <div className="timing-stats">
                      Time: <strong>{challengeElapsed}s</strong>
                    </div>
                  )}
                </div>

                {/* Progress Stepper */}
                <div className="stepper-vertical">
                  <div className={`step-item ${challengeStatus === "running" || challengeStatus === "completed" ? "active" : ""}`}>
                    <div className="step-bullet">1</div>
                    <div className="step-label">Keyword pre-filter (Top 2,000)</div>
                  </div>
                  <div className={`step-item ${challengeStatus === "completed" ? "active" : ""}`}>
                    <div className="step-bullet">2</div>
                    <div className="step-label">Honeypot trap screening</div>
                  </div>
                  <div className={`step-item ${challengeStatus === "completed" ? "active" : ""}`}>
                    <div className="step-bullet">3</div>
                    <div className="step-label">Consulting template filter</div>
                  </div>
                  <div className={`step-item ${challengeStatus === "completed" ? "active" : ""}`}>
                    <div className="step-bullet">4</div>
                    <div className="step-label">Behavioral signal weighting</div>
                  </div>
                  <div className={`step-item ${challengeStatus === "completed" ? "active" : ""}`}>
                    <div className="step-bullet">5</div>
                    <div className="step-label">Export validated submission.csv</div>
                  </div>
                </div>
              </section>

              {/* Simplified Target Job Profile */}
              <section className="panel-card minimal-card jd-summary-card">
                <h3>Target Hiring Specification</h3>
                <div className="jd-short-meta">
                  <div className="meta-tag"><strong>Role:</strong> Senior AI Engineer</div>
                  <div className="meta-tag"><strong>Exp:</strong> 5–9 Years (Noida/Pune)</div>
                  <div className="meta-tag"><strong>Target:</strong> Series-A Startups</div>
                </div>
                
                <div className="jd-section-mini">
                  <div className="mini-title">Key Capability Requirements</div>
                  <p className="mini-p">Vector search indexes (Pinecone, Qdrant), embeddings retrieval, ranking evals (NDCG, MRR).</p>
                </div>

                <div className="jd-section-mini">
                  <div className="mini-title">Hard Exclusions Applied</div>
                  <p className="mini-p">LangChain-only devs, academic/research-only, &gt;18m non-coding, IT consulting templates (TCS/Wipro/Infosys).</p>
                </div>
              </section>

            </div>

            {/* Right Main Panel: Metrics on top, split table & logs below */}
            <div className="challenge-main">
              
              {/* Minimal Metrics Header Row */}
              <div className="minimal-metrics-row">
                <div className="metric-box">
                  <span className="m-label">Pool Size</span>
                  <span className="m-value">{challengeAudit.scanned_count || 100000}</span>
                  <span className="m-sub">Candidate profiles scanned</span>
                </div>
                <div className="metric-box">
                  <span className="m-label">Honeypots Excluded</span>
                  <span className="m-value alert">{challengeAudit.honeypots_count || 0}</span>
                  <span className={`m-sub ${challengeAudit.honeypots_in_top100_count === 0 && challengeResults.length > 0 ? "pass-text" : ""}`}>
                    {challengeResults.length > 0
                      ? `${challengeAudit.honeypots_in_top100_count ?? 0} in top 100 (target: 0)`
                      : "Stage 2 trap filter"}
                  </span>
                </div>
                <div className="metric-box">
                  <span className="m-label">IT Services Blocked</span>
                  <span className="m-value alert">{challengeAudit.consulting_count || 0}</span>
                  <span className="m-sub">Consulting-only profiles excluded</span>
                </div>
                <div className="metric-box ndcg-focus-box">
                  <span className="m-label">NDCG@10 Focus</span>
                  <span className="m-value pass">TOP 10</span>
                  <span className="m-sub">50% of hackathon score — rows 1–10 highlighted</span>
                </div>
                <div className="metric-box">
                  <span className="m-label">Format Check</span>
                  <span className={`m-value ${challengeResults.length > 0 && validationErrors.length === 0 ? "pass" : "pending"}`}>
                    {challengeResults.length > 0 ? (validationErrors.length === 0 ? "PASS" : "FAIL") : "PENDING"}
                  </span>
                  <span className="m-sub">Official validator status</span>
                </div>
              </div>

              {/* Split results & logs */}
              <div className="challenge-bottom-split">
                
                {/* Ranked candidates list */}
                <section className="panel-card minimal-card results-list-card">
                  <div className="results-header-inline">
                    <div className="header-left">
                      <h3>Top 100 Match Outputs</h3>
                      {challengeResults.length > 0 && (
                        <span className="ndcg-badge">Ranks 1–10 drive NDCG@10 (50% weight)</span>
                      )}
                      {challengeResults.length > 0 && (
                        <a 
                          href={`${API_BASE}/api/challenge/results`}
                          download="submission.csv" 
                          className="download-btn-minimal"
                        >
                          Export CSV 📥
                        </a>
                      )}
                    </div>
                    <input 
                      type="text"
                      className="search-input-minimal"
                      placeholder="Filter ID, reasoning..."
                      value={challengeSearchQuery}
                      onChange={(e) => setChallengeSearchQuery(e.target.value)}
                    />
                  </div>

                  <div className="table-container-minimal">
                    {challengeResults.length === 0 ? (
                      <div className="empty-state-minimal">
                        <span>No ranked candidates. Start the runner pipeline to index and score.</span>
                      </div>
                    ) : (
                      <table className="candidate-table-minimal">
                        <thead>
                          <tr>
                            <th style={{ width: "50px" }}>Rank</th>
                            <th style={{ width: "110px" }}>Candidate ID</th>
                            <th style={{ width: "80px" }}>Score</th>
                            <th>Qualitative Alignment & Reason</th>
                          </tr>
                        </thead>
                        <tbody>
                          {challengeResults
                            .filter(r => 
                              r.candidate_id.toLowerCase().includes(challengeSearchQuery.toLowerCase()) || 
                              r.reasoning.toLowerCase().includes(challengeSearchQuery.toLowerCase())
                            )
                            .map((row, idx) => (
                              <tr
                                key={idx}
                                className={`candidate-row-minimal${row.rank <= 10 ? " top-ten-row" : ""}`}
                              >
                                <td>
                                  <span className={`rank-pill-minimal rank-${row.rank}`}>
                                    #{row.rank}
                                  </span>
                                </td>
                                <td className="monospace-id-cell">{row.candidate_id}</td>
                                <td className="score-cell">{row.score.toFixed(4)}</td>
                                <td className="reason-cell">"{row.reasoning}"</td>
                              </tr>
                            ))
                          }
                        </tbody>
                      </table>
                    )}
                  </div>
                </section>

                {/* Live Terminal logs */}
                <section className="panel-card minimal-card terminal-card-minimal">
                  <div className="terminal-header-minimal">
                    <div className="mac-dots-minimal">
                      <span className="dot dot-red" />
                      <span className="dot dot-yellow" />
                      <span className="dot dot-green" />
                    </div>
                    <span className="terminal-title">Runner Console</span>
                  </div>
                  <div className="terminal-content-minimal">
                    {challengeLogs ? (
                      challengeLogs.split("\n").map((line, idx) => {
                        if (!line.trim()) return null;
                        let className = "log-line";
                        if (line.includes("[SUCCESS]")) className += " success";
                        if (line.includes("[ERROR]")) className += " error";
                        if (line.includes("[WARNING]")) className += " warning";
                        if (line.includes("[INFO]")) className += " info";
                        return (
                          <div key={idx} className={className}>
                            <span className="prompt">$</span> {line}
                          </div>
                        );
                      })
                    ) : (
                      <div className="empty-logs">Logs will stream dynamically here...</div>
                    )}
                  </div>
                </section>

              </div>

            </div>

          </div>
        )}

      </div>

      {/* ----------------------------------------------------
         SLIDING PROFILE DETAILS DRAWER
         ---------------------------------------------------- */}
      <div 
        className={`drawer-overlay ${drawerOpen ? "active" : ""}`} 
        onClick={() => setDrawerOpen(false)} 
      />
      <div className={`drawer-container ${drawerOpen ? "open" : ""}`}>
        {activeCandidate && (
          <>
            <div className="drawer-header">
              <div className="drawer-header-left">
                <h2>
                  👤 {activeCandidate.name}
                  {activeCandidate.reviewed === 1 && (
                    <span className="reviewed-text-tag">Reviewed</span>
                  )}
                </h2>
                <p style={{ color: "var(--text-secondary)", fontSize: "0.85rem", marginTop: "4px" }}>
                  {activeCandidate.email}
                </p>
              </div>
              <button className="drawer-close" onClick={() => setDrawerOpen(false)}>✕</button>
            </div>

            <div className="drawer-body">
              {/* User Action Toggle: Mark as Reviewed */}
              <div className="review-action-panel">
                <label className="review-checkbox-wrapper">
                  <input 
                    type="checkbox" 
                    className="review-checkbox"
                    checked={activeCandidate.reviewed === 1}
                    onChange={(e) => handleReviewToggle(activeCandidate.id, e.target.checked)}
                  />
                  <span>Mark Candidate Review Done</span>
                </label>
                {activeCandidate.reviewed === 1 && (
                  <span className="review-meta">
                    Reviewed: {activeCandidate.reviewed_at}
                  </span>
                )}
              </div>

              {/* Tab Header Selector */}
              <div className="drawer-tabs">
                <button 
                  className={`tab-btn ${drawerTab === "matrix" ? "active" : ""}`}
                  onClick={() => setDrawerTab("matrix")}
                >
                  Skill-Role Matrix
                </button>
                <button 
                  className={`tab-btn ${drawerTab === "markdown" ? "active" : ""}`}
                  onClick={() => setDrawerTab("markdown")}
                >
                  Raw Layout Text
                </button>
              </div>

              {/* Tab Content Display */}
              <div className="tab-content">
                {drawerTab === "matrix" ? (
                  <div style={{ display: "flex", flexDirection: "column", gap: "1rem" }}>
                    <div>
                      <div className="detail-label" style={{ marginBottom: "0.5rem" }}>Roles & Experience</div>
                      <div className="roles-matched">
                        {activeCandidate.parsed_data?.roles?.map((r, i) => (
                          <span key={i} className="match-pill">
                            {r.title} ({formatYears(r.years)} years)
                          </span>
                        )) || <span style={{ color: "var(--text-muted)", fontSize: "0.8rem" }}>No parsed roles.</span>}
                      </div>
                    </div>

                    <div style={{ marginTop: "0.5rem" }}>
                      <div className="detail-label" style={{ marginBottom: "0.5rem" }}>Extracted Technologies</div>
                      <div className="skills-matched">
                        {activeCandidate.parsed_data?.skills?.map((s, i) => (
                          <span key={i} className="match-pill">{s}</span>
                        )) || <span style={{ color: "var(--text-muted)", fontSize: "0.8rem" }}>No parsed skills.</span>}
                      </div>
                    </div>
                  </div>
                ) : (
                  <div>
                    <div className="detail-label" style={{ marginBottom: "0.5rem" }}>Layout-Aware Resume Markdown (Docling)</div>
                    <pre className="raw-markdown-view">
                      {activeCandidate.doc_content || "No text available."}
                    </pre>
                  </div>
                )}
              </div>

            </div>
          </>
        )}
      </div>

    </div>
  );
}
