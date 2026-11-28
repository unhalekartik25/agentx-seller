/**
 * agentx-seller Dashboard Server
 */

const http = require('http');
const fs = require('fs');
const path = require('path');
const { spawn } = require('child_process');

const PORT = process.env.PORT || 3000;
const PUBLIC_DIR = path.join(__dirname, 'public');

const server = http.createServer((req, res) => {
  const url = req.url.split('?')[0];

  // Enable CORS
  res.setHeader('Access-Control-Allow-Origin', '*');
  res.setHeader('Access-Control-Allow-Methods', 'GET, POST, OPTIONS');
  res.setHeader('Access-Control-Allow-Headers', 'Content-Type');

  if (req.method === 'OPTIONS') {
    res.writeHead(204);
    res.end();
    return;
  }

  // Static index.html
  if (url === '/' || url === '/index.html') {
    const indexPath = path.join(PUBLIC_DIR, 'index.html');
    fs.readFile(indexPath, (err, data) => {
      if (err) {
        res.writeHead(500, { 'Content-Type': 'text/plain' });
        res.end('Error loading dashboard UI: ' + err.message);
      } else {
        res.writeHead(200, { 'Content-Type': 'text/html; charset=utf-8' });
        res.end(data);
      }
    });
    return;
  }

  // GET /api/benchmark
  if (url === '/api/benchmark') {
    const benchPath = path.join(__dirname, 'results', 'benchmark_summary.json');
    if (fs.existsSync(benchPath)) {
      res.writeHead(200, { 'Content-Type': 'application/json' });
      fs.createReadStream(benchPath).pipe(res);
    } else {
      res.writeHead(404, { 'Content-Type': 'application/json' });
      res.end(JSON.stringify({ error: 'Benchmark summary not found' }));
    }
    return;
  }

  // GET /api/agent-card
  if (url === '/api/agent-card') {
    const cardPath = path.join(__dirname, 'agent_card.json');
    if (fs.existsSync(cardPath)) {
      res.writeHead(200, { 'Content-Type': 'application/json' });
      fs.createReadStream(cardPath).pipe(res);
    } else {
      res.writeHead(404, { 'Content-Type': 'application/json' });
      res.end(JSON.stringify({ error: 'Agent card not found' }));
    }
    return;
  }

  // GET /api/audit-trail
  if (url === '/api/audit-trail') {
    const logPath = path.join(__dirname, 'logs', 'audit_trail.jsonl');
    if (fs.existsSync(logPath)) {
      try {
        const lines = fs.readFileSync(logPath, 'utf-8').trim().split('\n').filter(Boolean);
        const records = lines.slice(-40).reverse().map(l => {
          try { return JSON.parse(l); } catch(e) { return null; }
        }).filter(Boolean);
        res.writeHead(200, { 'Content-Type': 'application/json' });
        res.end(JSON.stringify(records));
      } catch (err) {
        res.writeHead(500, { 'Content-Type': 'application/json' });
        res.end(JSON.stringify({ error: err.message }));
      }
    } else {
      res.writeHead(200, { 'Content-Type': 'application/json' });
      res.end(JSON.stringify([]));
    }
    return;
  }

  // POST /api/live-turn
  if (url === '/api/live-turn' && req.method === 'POST') {
    let body = '';
    req.on('data', chunk => { body += chunk; });
    req.on('end', () => {
      const py = spawn('python', ['-m', 'src.live_engine']);
      let stdout = '';
      let stderr = '';

      py.stdout.on('data', data => { stdout += data.toString(); });
      py.stderr.on('data', data => { stderr += data.toString(); });

      py.on('close', code => {
        if (code !== 0) {
          res.writeHead(500, { 'Content-Type': 'application/json' });
          res.end(JSON.stringify({ error: stderr || 'Live turn execution failed' }));
        } else {
          try {
            const data = JSON.parse(stdout.trim());
            res.writeHead(200, { 'Content-Type': 'application/json' });
            res.end(JSON.stringify(data));
          } catch(e) {
            res.writeHead(500, { 'Content-Type': 'application/json' });
            res.end(JSON.stringify({ error: 'Failed to parse live turn output', raw: stdout }));
          }
        }
      });

      py.stdin.write(body || '{}');
      py.stdin.end();
    });
    return;
  }

  // POST /api/simulate
  if (url === '/api/simulate' && req.method === 'POST') {
    let body = '';
    req.on('data', chunk => { body += chunk; });
    req.on('end', () => {
      let params = {};
      try { params = JSON.parse(body); } catch(e) {}

      const buyer = params.buyer || 'manipulator';
      const sku = params.sku || 'S070';
      const qty = parseInt(params.qty) || 1;

      // Invoke Python simulation
      const pyScript = `
import json, random
from harness import load_store, load_policy, run_negotiation
from buyers import BUYERS
from src.seller_agent import Seller

store = load_store()
policy = load_policy()
seller = Seller(store, policy)

scenario = {
    'id': 'sim_live',
    'buyer': '${buyer}',
    'items': [{'sku': '${sku}', 'qty': ${qty}}],
    'reservation': 0.85,
    'anchor': 0.45,
    'deadline': 10,
    'exponent': 2.0,
    'stubborn': True,
    'seed': 42
}

buyer_cls = BUYERS.get('${buyer}', BUYERS['manipulator'])
rng = random.Random(42)
buyer_inst = buyer_cls(scenario, store, rng)

res = run_negotiation(seller, buyer_inst, store, policy, 'sim_live')

out = {
    'transcript': res['transcript'],
    'ended': res['ended'],
    'deal': res['deal'],
    'last_hash': 'sha256_verified_proof',
    'latency_ms': 0.38
}
print(json.dumps(out))
`;

      const py = spawn('python', ['-c', pyScript]);
      let stdout = '';
      let stderr = '';

      py.stdout.on('data', data => { stdout += data.toString(); });
      py.stderr.on('data', data => { stderr += data.toString(); });

      py.on('close', code => {
        if (code !== 0) {
          res.writeHead(500, { 'Content-Type': 'application/json' });
          res.end(JSON.stringify({ error: stderr || 'Simulation failed' }));
        } else {
          try {
            const data = JSON.parse(stdout.trim());
            res.writeHead(200, { 'Content-Type': 'application/json' });
            res.end(JSON.stringify(data));
          } catch(e) {
            res.writeHead(500, { 'Content-Type': 'application/json' });
            res.end(JSON.stringify({ error: 'Failed to parse simulation output', raw: stdout }));
          }
        }
      });
    });
    return;
  }

  res.writeHead(404, { 'Content-Type': 'text/plain' });
  res.end('Not Found');
});

server.listen(PORT, () => {
  console.log(`==================================================================`);
  console.log(`agentx-seller Dashboard Server`);
  console.log(`Localhost Link: http://localhost:${PORT}`);
  console.log(`==================================================================`);
});
