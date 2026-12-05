const $ = (id) => document.getElementById(id);
const fromSelect = $('from-currency');
const toSelect = $('to-currency');
let currencyList = [];
let requestId = 0;

function symbolFor(item) {
  if (item.code === 'EINR') return 'e₹';
  const symbols = { INR:'₹', USD:'$', EUR:'€', GBP:'£', JPY:'¥', AED:'د.إ', CAD:'C$', AUD:'A$', CHF:'Fr', SGD:'S$' };
  return symbols[item.code] || item.symbol || item.code;
}
function flagFor(code) {
  const regions = {IN:'IN',US:'US',EU:'EU',GB:'GB',JP:'JP',AE:'AE',CA:'CA',AU:'AU',CH:'CH',SG:'SG',BR:'BR',CN:'CN',NZ:'NZ',KR:'KR',MX:'MX',ZA:'ZA',TR:'TR',ID:'ID',IL:'IL',TH:'TH',PH:'PH',MY:'MY',HK:'HK',DK:'DK',SE:'SE',NO:'NO',IS:'IS',PL:'PL',CZ:'CZ',HU:'HU',RO:'RO'};
  if (code === 'EUR') return '🇪🇺';
  const region = regions[code];
  return region ? String.fromCodePoint(...[...region].map(ch => 127397 + ch.charCodeAt(0))) : (['BTC','ETH','USDT','USDC','BNB','SOL','XRP'].includes(code) ? '◆' : '');
}
function fillSelect(select, query = '') {
  const previous = select.value;
  const q = query.trim().toLowerCase();
  const filtered = currencyList.filter(c => `${c.code} ${c.name} ${c.category}`.toLowerCase().includes(q));
  select.innerHTML = filtered.map(c => `<option value="${c.code}">${flagFor(c.code)} ${c.code} — ${c.name}</option>`).join('');
  if (filtered.some(c => c.code === previous)) select.value = previous;
  else if (filtered.length) select.value = filtered[0].code;
  updateLabels();
}
function currentItem(select) { return currencyList.find(c => c.code === select.value); }
function updateLabels() {
  const a = currentItem(fromSelect), b = currentItem(toSelect);
  if (a) { $('from-name').textContent = `${flagFor(a.code)} ${a.name} · ${a.code}`; $('from-symbol').textContent = symbolFor(a); }
  if (b) { $('to-name').textContent = `${flagFor(b.code)} ${b.name} · ${b.code}`; $('to-symbol').textContent = symbolFor(b); }
}
function formatted(value, code) {
  try { return new Intl.NumberFormat(undefined, { maximumSignificantDigits: 12 }).format(Number(value)) + ` ${code}`; }
  catch { return `${value} ${code}`; }
}
async function convert() {
  const amount = $('amount').value;
  const from = fromSelect.value, to = toSelect.value;
  updateLabels();
  if (!amount || Number(amount) <= 0 || !Number.isFinite(Number(amount))) {
    $('result').textContent = '—'; $('status').textContent = 'Enter an amount greater than zero.'; $('status').className = 'status'; $('updated').textContent = ''; return;
  }
  const id = ++requestId;
  $('status').textContent = 'Getting the latest available rate…'; $('status').className = 'status'; $('result').textContent = '…';
  try {
    const response = await fetch('/api/v1/convert', { method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({from_currency:from,to_currency:to,amount}) });
    const data = await response.json();
    if (id !== requestId) return;
    if (!response.ok) throw new Error(data.detail || 'Conversion temporarily unavailable.');
    $('result').textContent = formatted(data.converted_amount, to);
    $('rate-line').textContent = `1 ${from} = ${formatted(data.exchange_rate, to)} · ${data.rate_source}`;
    $('updated').textContent = `Rate date: ${data.last_updated}`;
    $('status').textContent = data.rate_status === 'updated' ? 'Reference conversion ready' : 'Using a cached rate';
    $('status').className = 'status';
  } catch (err) {
    if (id !== requestId) return;
    $('result').textContent = 'Unavailable'; $('status').textContent = err.message; $('status').className = 'status error'; $('updated').textContent = '';
  }
}
async function init() {
  try {
    const response = await fetch('/api/v1/currencies');
    if (!response.ok) throw new Error('Could not load supported currencies.');
    currencyList = (await response.json()).currencies;
    fillSelect(fromSelect); fillSelect(toSelect);
    fromSelect.value = currencyList.some(c => c.code === 'INR') ? 'INR' : 'USD';
    toSelect.value = currencyList.some(c => c.code === 'USD') ? 'USD' : currencyList[0].code;
    updateLabels(); convert();
  } catch (err) { $('status').textContent = err.message; $('status').className = 'status error'; }
}
$('from-search').addEventListener('input', e => fillSelect(fromSelect, e.target.value));
$('to-search').addEventListener('input', e => fillSelect(toSelect, e.target.value));
fromSelect.addEventListener('change', convert); toSelect.addEventListener('change', convert);
$('amount').addEventListener('input', convert);
$('swap').addEventListener('click', () => {
  const oldFrom = fromSelect.value, oldTo = toSelect.value;
  const oldOutput = Number.parseFloat(($('result').textContent || '').replace(/,/g, ''));
  fromSelect.value = oldTo; toSelect.value = oldFrom;
  if (Number.isFinite(oldOutput)) $('amount').value = String(oldOutput);
  $('from-search').value = ''; $('to-search').value = '';
  convert();
});
init();

// Natural-language currency identification
async function identifyCurrencyQuery() {
  const input = $('currency-query');
  const status = $('smart-search-status');
  const button = $('currency-query-submit');
  const query = input.value.trim();

  if (!query) {
    status.textContent = 'Please enter two currencies to convert.';
    status.className = 'error';
    return;
  }

  button.disabled = true;
  button.textContent = 'Searching...';
  status.textContent = 'Identifying currencies...';
  status.className = '';

  try {
    const response = await fetch('/api/v1/ai/identify', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ text: query })
    });

    const data = await response.json();

    if (!response.ok) {
      throw new Error(data.detail || 'Currency search is unavailable.');
    }

    if (!data.success) {
      throw new Error(data.message || 'Could not identify both currencies.');
    }

    const sourceExists = currencyList.some(c => c.code === data.from_currency);
    const targetExists = currencyList.some(c => c.code === data.to_currency);

    if (!sourceExists || !targetExists) {
      throw new Error('One of the identified currencies is not supported.');
    }

    fromSelect.value = data.from_currency;
    toSelect.value = data.to_currency;
    if (data.amount !== null && data.amount !== undefined) {
      $('amount').value = String(data.amount);
   }

    $('from-search').value = '';
    $('to-search').value = '';

    status.textContent = `✓ ${data.from_currency} → ${data.to_currency} selected`;
    status.className = '';

    await convert();

  } catch (error) {
    status.textContent = error.message;
    status.className = 'error';
  } finally {
    button.disabled = false;
    button.textContent = 'Search';
  }
}

$('currency-query-submit').addEventListener('click', identifyCurrencyQuery);

$('currency-query').addEventListener('keydown', event => {
  if (event.key === 'Enter') {
    event.preventDefault();
    identifyCurrencyQuery();
  }
});

// Optional browser voice recognition
const SpeechRecognition =
  window.SpeechRecognition || window.webkitSpeechRecognition;

$('voice-search').addEventListener('click', () => {
  const status = $('smart-search-status');

  if (!SpeechRecognition) {
    status.textContent = 'Voice search is not supported in this browser. Please type your request.';
    status.className = 'error';
    return;
  }

  const recognition = new SpeechRecognition();
  recognition.lang = 'en-IN';
  recognition.interimResults = false;
  recognition.maxAlternatives = 1;

  status.textContent = 'Listening...';
  status.className = '';

  recognition.onresult = event => {
    const transcript = event.results[0][0].transcript;
    $('currency-query').value = transcript;
    identifyCurrencyQuery();
  };

  recognition.onerror = event => {
    status.textContent = `Voice search error: ${event.error}. You can type instead.`;
    status.className = 'error';
  };

  recognition.onend = () => {
    if (status.textContent === 'Listening...') {
      status.textContent = 'No speech detected. Try again or type your request.';
    }
  };

  try {
    recognition.start();
  } catch {
    status.textContent = 'Could not start voice search. Please try again.';
    status.className = 'error';
  }
});
