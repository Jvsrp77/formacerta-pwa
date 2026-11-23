// Verificação funcional do FormaCerta AI com entradas sintéticas.
// Uso (a partir da raiz do projeto, Node.js >= 21):
//   node --experimental-default-type=module tests/run_tests.mjs
// Gera test_report.json no diretório atual.
// Executa os módulos REAIS do projeto em Node.js — nenhuma lógica é reimplementada aqui,
// exceto os geradores de trajetória e os gabaritos esperados.
import fs from 'node:fs';

// Relógio simulado: calcularVelocidadeAngular usa performance.now().
let fakeNow = 1000;
Object.defineProperty(globalThis, 'performance', { value: { now: () => fakeNow }, configurable: true });
// dom.js só guarda referências de elementos; um document vazio basta para importar etapa3.
// A chave "múltiplos ângulos" nasce ligada no index.html (checked), então o stub devolve checked: true.
const elementStub = () => ({ checked: true, value: '', style: {}, textContent: '', addEventListener() {}, classList: { add() {}, remove() {}, toggle() {} } });
globalThis.document = { getElementById: () => elementStub() };

const { calculateAngle } = await import('../js/core/geometry.js');
const { EXERCISES } = await import('../js/config/exercises.js');
const { state, resetSeriesState } = await import('../js/core/state.js');
const { avaliarRepeticao, avaliarPostura } = await import('../js/pipeline/etapa4-avaliacao.js');
const { analisarBiomecanica } = await import('../js/pipeline/etapa3-biomecanica.js');
const { FORM_THRESHOLDS, SPARKLINE_POINTS } = await import('../js/config/constants.js');

const report = { groups: {}, probes: {}, details: {} };
const group = (name) => (report.groups[name] = { total: 0, passed: 0, failures: [] });
function check(g, ok, label) {
  g.total++;
  if (ok) g.passed++; else g.failures.push(label);
}

// PRNG determinístico (LCG) para os casos aleatórios
let seed = 20260506;
const rnd = () => ((seed = (seed * 1664525 + 1013904223) % 4294967296) / 4294967296);

/* ───────────── T1 — goniometria (calculateAngle) ───────────── */
{
  const g = group('T1 Cálculo do ângulo');
  let maxErr = 0;
  const rad = (d) => (d * Math.PI) / 180;
  for (let deg = 0; deg <= 180; deg += 15) {
    const a = { x: 1, y: 0 }, b = { x: 0, y: 0 }, c = { x: Math.cos(rad(deg)), y: Math.sin(rad(deg)) };
    const err = Math.abs(calculateAngle(a, b, c) - deg);
    maxErr = Math.max(maxErr, err);
    check(g, err < 1e-6, `θ=${deg}° erro=${err}`);
  }
  // invariância a translação, rotação e escala (50 casos pseudo-aleatórios)
  for (let i = 0; i < 50; i++) {
    const deg = rnd() * 180, s = 0.05 + rnd() * 2, phi = rnd() * 2 * Math.PI, tx = rnd(), ty = rnd();
    const tf = (p) => ({ x: s * (p.x * Math.cos(phi) - p.y * Math.sin(phi)) + tx, y: s * (p.x * Math.sin(phi) + p.y * Math.cos(phi)) + ty });
    const a = tf({ x: 1, y: 0 }), b = tf({ x: 0, y: 0 }), c = tf({ x: Math.cos(rad(deg)), y: Math.sin(rad(deg)) });
    const err = Math.abs(calculateAngle(a, b, c) - deg);
    maxErr = Math.max(maxErr, err);
    check(g, err < 1e-6, `caso aleatório ${i} erro=${err}`);
  }
  check(g, calculateAngle({ x: 0, y: 0 }, { x: 0, y: 0 }, { x: 1, y: 1 }) === 0, 'vetor degenerado');
  report.details.maxAngleError = maxErr;
}

/* ───────────── T2 — máquina de estados das repetições ───────────── */
const HZ = 20, DT_MS = 1000 / HZ;           // 20 quadros/s (valor observado no HUD)
function repTrajectory(rest, peak, seconds) {
  const n = Math.round(seconds * HZ), out = [];
  for (let i = 0; i < 10; i++) out.push(rest);                       // 0,5 s em repouso
  for (let i = 1; i <= n; i++) out.push(rest + (peak - rest) * (1 - Math.cos((2 * Math.PI * i) / n)) / 2);
  for (let i = 0; i < 10; i++) out.push(rest);
  return out;
}
function runSeries(key, kinds, seconds = 2) {
  const ex = EXERCISES[key];
  state.currentExerciseKey = key; state.currentExercise = ex; resetSeriesState();
  const up = ex.direction === 'up';
  const rest = up ? ex.standing - 10 : ex.standing + 10;
  const mid = (ex.goodMin + ex.goodMax) / 2;
  const peaks = {
    valid: mid,
    deep: up ? ex.goodMax + 15 : ex.goodMin - 15,     // atravessa a faixa e passa do ponto
    shallow: up ? ex.goodMin - 15 : ex.goodMax + 15    // para antes da faixa
  };
  const verdicts = [];
  for (const kind of kinds) {
    let verdict = null;
    for (const angle of repTrajectory(rest, peaks[kind], seconds)) {
      const r = avaliarRepeticao(angle);
      if (r && r.repResult) verdict = r.repResult;
    }
    verdicts.push(verdict);
  }
  return verdicts;
}
{
  const g = group('T2 Contagem de repetições');
  const kinds = ['valid', 'shallow', 'valid', 'deep', 'valid', 'shallow', 'valid', 'valid', 'shallow', 'valid'];
  const expected = { valid: 'good', deep: 'good', shallow: 'bad' };
  report.details.series = {};
  for (const key of Object.keys(EXERCISES)) {
    const verdicts = runSeries(key, kinds);
    kinds.forEach((k, i) => check(g, verdicts[i] === expected[k], `${key} rep ${i + 1} (${k}) → ${verdicts[i]}`));
    report.details.series[key] = { good: verdicts.filter((v) => v === 'good').length, bad: verdicts.filter((v) => v === 'bad').length };
  }
  // descanso do circuito não conta repetições
  const ex = EXERCISES.squat; state.currentExercise = ex; resetSeriesState(); state.inRestPeriod = true;
  check(g, avaliarRepeticao(90) === null && avaliarRepeticao(170) === null, 'descanso do circuito ignora movimento');
  state.inRestPeriod = false;
}

/* ───────────── T3 — regras de desvio postural ───────────── */
{
  const g = group('T3 Desvios posturais');
  const lm = (kneeGap, ankleGap) => {
    const a = [];
    a[25] = { x: 0.5 - kneeGap / 2, y: 0.6 }; a[26] = { x: 0.5 + kneeGap / 2, y: 0.6 };
    a[27] = { x: 0.5 - ankleGap / 2, y: 0.9 }; a[28] = { x: 0.5 + ankleGap / 2, y: 0.9 };
    return a;
  };
  const use = (key) => { state.currentExerciseKey = key; state.currentExercise = EXERCISES[key]; };
  const S = EXERCISES.squat.messages;

  use('squat');
  check(g, avaliarPostura(lm(0.10, 0.20), 170) === S.valgus, 'valgo: joelhos 0,10 / tornozelos 0,20');
  check(g, avaliarPostura(lm(0.12, 0.20), 170) === null, 'sem valgo: joelhos 0,12 / tornozelos 0,20');
  check(g, avaliarPostura(lm(0.001, 0.01), 170) === null, 'perfil (tornozelos ≤ 0,02): checagem ignorada');
  check(g, avaliarPostura(lm(0.12, 0.20), FORM_THRESHOLDS.trunkLean - 1) === S.posture, 'tronco 144° → alerta');
  check(g, avaliarPostura(lm(0.12, 0.20), FORM_THRESHOLDS.trunkLean) === null, 'tronco 145° → sem alerta');
  check(g, avaliarPostura(lm(0.12, 0.20), FORM_THRESHOLDS.trunkLean + 1) === null, 'tronco 146° → sem alerta');
  check(g, avaliarPostura(lm(0.10, 0.20), 100) === S.valgus, 'prioridade: valgo vence tronco inclinado');
  check(g, avaliarPostura(lm(0.12, 0.20), null) === null, 'sem ângulo secundário → sem alerta');

  use('pushup');
  check(g, avaliarPostura(lm(0.12, 0.20), FORM_THRESHOLDS.spineAlignment - 1) === EXERCISES.pushup.messages.spine, 'coluna 159° → alerta');
  check(g, avaliarPostura(lm(0.12, 0.20), FORM_THRESHOLDS.spineAlignment) === null, 'coluna 160° → sem alerta');
  check(g, avaliarPostura(lm(0.05, 0.20), 170) === null, 'flexão não checa valgo');

  use('bicep');
  check(g, avaliarPostura(lm(0.12, 0.20), FORM_THRESHOLDS.shoulderCheating - 1) === EXERCISES.bicep.messages.cheating, 'ombro 149° → alerta de "roubo"');
  check(g, avaliarPostura(lm(0.12, 0.20), FORM_THRESHOLDS.shoulderCheating) === null, 'ombro 150° → sem alerta');

  for (const key of ['lateral_raise', 'lunge']) {
    use(key);
    check(g, avaliarPostura(lm(0.05, 0.20), 90) === null, `${key}: sem regra postural ativa`);
  }
}

/* ───────────── T4 — etapa biomecânica (landmarks → ângulo, ω, perda de velocidade) ───────────── */
function landmarksForElbow(deg) {
  const r = 0.2, rad = (deg * Math.PI) / 180, a = [];
  a[14] = { x: 0.5, y: 0.5 };                                      // cotovelo (pivô)
  a[12] = { x: 0.5 + r, y: 0.5 };                                  // ombro
  a[16] = { x: 0.5 + r * Math.cos(rad), y: 0.5 + r * Math.sin(rad) }; // punho
  return a;
}
function driveAngle(startDeg, omega, seconds, frameMs) {
  const out = [];
  const steps = Math.round((seconds * 1000) / frameMs);
  for (let i = 0; i <= steps; i++) {
    fakeNow += frameMs;
    const deg = startDeg - omega * ((i * frameMs) / 1000);
    out.push(analisarBiomecanica(landmarksForElbow(deg)));
  }
  return out;
}
{
  const g = group('T4 Etapa biomecânica');
  state.currentExerciseKey = 'pushup'; state.currentExercise = EXERCISES.pushup; resetSeriesState();
  fakeNow += 5000; state.lastAngleTime = fakeNow; state.lastAngleValue = 170;

  // (a) ângulo medido = ângulo imposto (aprox. de 1°, pois a exibição arredonda)
  const frames = driveAngle(170, 120, 1.0, 55);                   // ~18 quadros/s, 120 °/s
  const errs = frames.map((m, i) => Math.abs(m.angle - (170 - 120 * ((i * 55) / 1000))));
  check(g, Math.max(...errs) < 1e-6, `ângulo principal reproduz a entrada (erro máx. ${Math.max(...errs)})`);

  // (b) velocidade angular imposta de 120 °/s
  const sampled = frames.filter((m) => m.vbtSampled).map((m) => m.vbtSpeed).slice(1); // descarta a amostra de inicialização (Δθ = 0)
  const meanV = sampled.reduce((s, v) => s + v, 0) / sampled.length;
  report.details.omega120 = { mean: meanV, min: Math.min(...sampled), max: Math.max(...sampled), n: sampled.length };
  check(g, Math.abs(meanV - 120) <= 12, `ω médio medido ${meanV.toFixed(1)} °/s para 120 °/s impostos (tolerância 10%)`);

  // (c) perda de velocidade: 1ª repetição de referência a 120 °/s, depois 90 °/s → ~25%
  resetSeriesState(); state.goodRepsCount = 1; fakeNow += 5000; state.lastAngleTime = fakeNow; state.lastAngleValue = 170;
  driveAngle(170, 120, 0.8, 55);                                  // define a referência
  const ref = state.firstRepVbtSpeed;
  const slow = driveAngle(160, 90, 1.0, 55).filter((m) => m.velocityLoss !== null && m.vbtSampled);
  const lossMean = slow.reduce((s, m) => s + m.velocityLoss, 0) / slow.length;
  report.details.velocityLoss = { reference: ref, measuredLossMean: lossMean };
  check(g, ref > 0 && Math.abs(lossMean - 25) <= 5, `perda de velocidade média ${lossMean.toFixed(1)}% (esperado ≈25%)`);

  // (d) janela deslizante do gráfico limitada a SPARKLINE_POINTS
  resetSeriesState();
  for (let i = 0; i < 100; i++) { fakeNow += 55; analisarBiomecanica(landmarksForElbow(100 + (i % 40))); }
  check(g, state.sparklineData.length === SPARKLINE_POINTS, `gráfico mantém ${state.sparklineData.length}/${SPARKLINE_POINTS} pontos`);
}

/* ───────────── Sondas de limitação (comportamento observado, não aprovado/reprovado) ───────────── */
{
  // L1 — sem histerese: oscilação de 2° abaixo do limiar de repouso fecha uma "repetição incompleta"
  const ex = EXERCISES.pushup; state.currentExercise = ex; state.currentExerciseKey = 'pushup'; resetSeriesState();
  let verdict = null;
  for (const a of [ex.standing + 6, ex.standing + 3, ex.standing - 2, ex.standing + 3, ex.standing + 6]) {
    const r = avaliarRepeticao(a); if (r && r.repResult) verdict = r.repResult;
  }
  report.probes.microDip = { amplitudeDeg: 2, verdict };

  // L2 — janela angular pulada por amostragem: elevação lateral (janela 80–95°), 16 fases da grade de amostragem
  const lr = EXERCISES.lateral_raise; state.currentExercise = lr; state.currentExerciseKey = 'lateral_raise';
  const window = lr.goodMax - lr.goodMin;
  const rows = [];
  for (const omega of [150, 300, 450, 600, 900]) {
    const step = omega / HZ; let missed = 0; const PHASES = 16;
    for (let p = 0; p < PHASES; p++) {
      resetSeriesState();
      const off = (p / PHASES) * step; let verdict = null; const traj = [];
      for (let a = lr.standing - 10 + off; a < 125; a += step) traj.push(a);
      for (let a = traj[traj.length - 1] - step; a > lr.standing - 10; a -= step) traj.push(a);
      traj.push(lr.standing - 10);
      for (const a of traj) { const r = avaliarRepeticao(a); if (r && r.repResult) verdict = r.repResult; }
      if (verdict !== 'good') missed++;
    }
    rows.push({ omega, stepDeg: step, phases: PHASES, misclassified: missed });
  }
  report.probes.windowSkip = { windowDeg: window, hz: HZ, rows };
}

/* ───────────── Saída ───────────── */
let totalAll = 0, passedAll = 0;
for (const [name, g] of Object.entries(report.groups)) {
  totalAll += g.total; passedAll += g.passed;
  console.log(`${name}: ${g.passed}/${g.total}${g.failures.length ? '  FALHAS: ' + JSON.stringify(g.failures) : ''}`);
}
console.log(`TOTAL: ${passedAll}/${totalAll}`);
console.log(JSON.stringify({ details: report.details, probes: report.probes }, null, 2));
fs.writeFileSync('test_report.json', JSON.stringify(report, null, 2));
