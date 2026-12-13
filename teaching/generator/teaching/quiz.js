// Self-check quiz: questions drawn from a question bank, with immediate explanations.
// The data (BANK, KONYV) come from the JSON embedded by the generator. No external dependencies.
(function () {
  'use strict';
  const B = window.BANK, K = window.KONYV;
  const DB = 12;
  const $ = (sel, el) => (el || document).querySelector(sel);
  const el = (tag, attrs, ...kids) => {
    const e = document.createElement(tag);
    for (const [k, v] of Object.entries(attrs || {})) {
      if (k === 'class') e.className = v;
      else if (k === 'html') e.innerHTML = v;
      else if (k.startsWith('on')) e.addEventListener(k.slice(2), v);
      else e.setAttribute(k, v);
    }
    for (const c of kids.flat()) if (c != null) e.append(c.nodeType ? c : document.createTextNode(c));
    return e;
  };
  const kever = (a, r) => { a = a.slice(); for (let i = a.length - 1; i > 0; i--) { const j = Math.floor(r() * (i + 1)); [a[i], a[j]] = [a[j], a[i]]; } return a; };
  const rnd = Math.random;
  const tarol = {
    get(k) { try { return JSON.parse(localStorage.getItem(k)); } catch (e) { return null; } },
    set(k, v) { try { localStorage.setItem(k, JSON.stringify(v)); } catch (e) { /* private mode */ } }
  };
  const kulcs = 'quiz:' + K.rovid + ':' + B.chapter;

  // ---- drawing: stratified by section, mixed in type
  function sorsol(osszes) {
    const kerd = B.kerdesek.slice();
    if (osszes) return kever(kerd, rnd);
    const szak = {};
    kever(kerd, rnd).forEach(q => { (szak[q.szakasz || '-'] = szak[q.szakasz || '-'] || []).push(q); });
    const sorok = kever(Object.values(szak), rnd);
    const ki = [];
    while (ki.length < Math.min(DB, kerd.length)) {
      let volt = false;
      for (const s of sorok) { if (s.length && ki.length < DB) { ki.push(s.shift()); volt = true; } }
      if (!volt) break;
    }
    return ki;
  }

  let sor = [], idx = 0, pont = 0, valaszok = [];

  function szam(s) {
    s = String(s).replace(/\s/g, '');
    s = s.includes('.') ? s.replace(/,/g, '') : s.replace(',', '.');   // 1,234.5 or 0,5
    return parseFloat(s);
  }
  function fmt(x) { return String(x); }

  function szakaszLink(q) {
    if (!q.szakasz || !K.hivatkozasok[q.szakasz]) return null;
    const h = K.hivatkozasok[q.szakasz];
    return el('a', { href: h.url, target: '_blank', rel: 'noopener' }, 'Textbook: ' + h.szam + ' ' + h.cim);
  }

  function kerdesNezet() {
    const q = sor[idx];
    const tart = $('#tartalom');
    tart.innerHTML = '';
    const halado = el('div', { class: 'halado' }, el('div', { class: 'csik', style: 'width:' + (100 * idx / sor.length) + '%' }));
    const fej = el('div', { class: 'qfej' }, el('span', {}, 'Question ' + (idx + 1) + ' of ' + sor.length), el('span', { class: 'tipus' }, {
      egy: 'one correct answer', tobb: 'more than one answer may be correct', igaz: 'true or false', szam: 'calculation', par: 'matching'
    }[q.tipus] || ''));
    const doboz = el('section', { class: 'kerdes', 'aria-live': 'polite' });
    doboz.append(el('h2', {}, q.kerdes || q.allitas));
    if (q.tipus === 'igaz' && q.kerdes && q.allitas) doboz.append(el('p', { class: 'allitas' }, '“' + q.allitas + '”'));
    const urlap = el('form', { class: 'valaszok', onsubmit: e => { e.preventDefault(); ellenoriz(); } });
    let olvas;
    if (q.tipus === 'egy' || q.tipus === 'tobb') {
      const sorrend = kever(q.valaszok.map((v, i) => i), rnd);
      const t = q.tipus === 'egy' ? 'radio' : 'checkbox';
      sorrend.forEach((i, j) => {
        urlap.append(el('label', { class: 'opcio' }, el('input', { type: t, name: 'v', value: i }), el('span', { class: 'betu' }, 'ABCDEFGH'[j] + ')'), el('span', {}, q.valaszok[i])));
      });
      olvas = () => [...urlap.querySelectorAll('input:checked')].map(x => +x.value);
    } else if (q.tipus === 'igaz') {
      ['True', 'False'].forEach((v, i) => urlap.append(el('label', { class: 'opcio' }, el('input', { type: 'radio', name: 'v', value: i === 0 ? '1' : '0' }), el('span', {}, v))));
      olvas = () => { const x = urlap.querySelector('input:checked'); return x ? x.value === '1' : null; };
    } else if (q.tipus === 'szam') {
      const inp = el('input', { type: 'text', inputmode: 'decimal', autocomplete: 'off', 'aria-label': 'Answer' });
      urlap.append(el('div', { class: 'szamsor' }, inp, el('span', { class: 'egyseg' }, q.egyseg || '')));
      urlap.append(el('p', { class: 'megj' }, 'Use a decimal point (a decimal comma is also accepted)' + (q.tures ? '; tolerance ±' + fmt(q.tures) + (q.relativ ? '%' : '') + '.' : '.')));
      olvas = () => inp.value.trim() === '' ? null : szam(inp.value);
      setTimeout(() => inp.focus(), 50);
    } else if (q.tipus === 'par') {
      const jobb = kever(q.parok.map((p, i) => i), rnd);
      q.parok.forEach((p, i) => {
        const s = el('select', { 'data-i': i }, el('option', { value: '' }, '– choose –'), ...jobb.map(j => el('option', { value: j }, q.parok[j][1])));
        urlap.append(el('div', { class: 'parsor' }, el('span', { class: 'bal' }, p[0]), s));
      });
      olvas = () => [...urlap.querySelectorAll('select')].map(s => s.value === '' ? null : +s.value);
    }
    const gombok = el('div', { class: 'gombok' }, el('button', { type: 'submit' }, 'Check'));
    urlap.append(gombok);
    doboz.append(urlap);
    const visszajelzes = el('div', { class: 'visszajelzes', hidden: '' });
    urlap.insertBefore(visszajelzes, gombok);
    tart.append(halado, fej, doboz);

    function ellenoriz() {
      const v = olvas();
      if (v == null || (Array.isArray(v) && (v.length === 0 || v.some(x => x == null) && q.tipus === 'par'))) {
        visszajelzes.hidden = false; visszajelzes.className = 'visszajelzes figyelem';
        visszajelzes.textContent = 'Please answer first!'; return;
      }
      let jo = false, reszpont = 0, helyesSzoveg = '';
      if (q.tipus === 'egy') { jo = v.length === 1 && v[0] === q.helyes; helyesSzoveg = q.valaszok[q.helyes]; }
      else if (q.tipus === 'tobb') {
        const h = new Set(q.helyes); jo = v.length === h.size && v.every(x => h.has(x));
        helyesSzoveg = q.helyes.map(i => q.valaszok[i]).join('; ');
      } else if (q.tipus === 'igaz') { jo = v === q.helyes; helyesSzoveg = q.helyes ? 'true' : 'false'; }
      else if (q.tipus === 'szam') {
        const t = q.relativ ? Math.abs(q.valasz) * (q.tures || 1) / 100 : (q.tures != null ? q.tures : Math.abs(q.valasz) * 0.01);
        jo = Math.abs(v - q.valasz) <= t + 1e-9; helyesSzoveg = fmt(q.valasz) + (q.egyseg ? ' ' + q.egyseg : '');
      } else if (q.tipus === 'par') {
        const db = v.filter((x, i) => x === i).length; reszpont = db / q.parok.length; jo = db === q.parok.length;
        helyesSzoveg = q.parok.map(p => p[0] + ' – ' + p[1]).join('; ');
      }
      const kapott = jo ? 1 : (q.tipus === 'par' ? reszpont : 0);
      pont += kapott;
      valaszok.push({ q, jo, kapott });
      urlap.querySelectorAll('input,select').forEach(x => x.disabled = true);
      // marking the options
      if (q.tipus === 'egy' || q.tipus === 'tobb') {
        const h = new Set(q.tipus === 'egy' ? [q.helyes] : q.helyes);
        urlap.querySelectorAll('label.opcio').forEach(l => {
          const i = +l.querySelector('input').value;
          if (h.has(i)) l.classList.add('helyes');
          else if (l.querySelector('input').checked) l.classList.add('rossz');
        });
      }
      if (q.tipus === 'par') {
        urlap.querySelectorAll('select').forEach((s, i) => s.parentElement.classList.add(+s.value === i ? 'helyes' : 'rossz'));
      }
      visszajelzes.hidden = false;
      visszajelzes.className = 'visszajelzes ' + (jo ? 'jo' : 'nemjo');
      visszajelzes.innerHTML = '';
      visszajelzes.append(el('strong', {}, jo ? 'Correct.' : (q.tipus === 'par' && kapott > 0 ? 'Partly correct (' + Math.round(kapott * 100) + '%).' : 'Not correct.')));
      if (!jo) visszajelzes.append(el('p', {}, 'The correct answer: ' + helyesSzoveg));
      if (q.magyarazat) visszajelzes.append(el('p', {}, q.magyarazat));
      const l = szakaszLink(q); if (l) visszajelzes.append(el('p', { class: 'link' }, l));
      gombok.innerHTML = '';
      gombok.append(el('button', { type: 'button', onclick: () => { idx++; idx < sor.length ? kerdesNezet() : eredmeny(); } }, idx + 1 < sor.length ? 'Next question' : 'Result'));
      gombok.querySelector('button').focus();
    }
  }

  function eredmeny() {
    const tart = $('#tartalom');
    tart.innerHTML = '';
    const sz = Math.round(100 * pont / sor.length);
    const legjobb = tarol.get(kulcs) || 0;
    if (sz > legjobb) tarol.set(kulcs, sz);
    const ert = sz >= 85 ? 'Excellent: you have a firm grasp of the main ideas of the chapter.' : sz >= 65 ? 'Good result; it is worth rereading the sections of the incorrect answers below.' :
      sz >= 40 ? 'Partly successful. Reread the marked sections, then try a new set of questions.' : 'It is worth reading the chapter again and then requesting a new set of questions.';
    tart.append(el('section', { class: 'eredmeny' },
      el('h2', {}, 'Result: ' + (Math.round(pont * 10) / 10).toString() + ' / ' + sor.length + ' points (' + sz + '%)'),
      el('p', {}, ert),
      el('p', { class: 'megj' }, 'Your best result so far on this device: ' + Math.max(sz, legjobb) + '%. (The data are stored only in your browser.)')));
    const lista = el('ol', { class: 'osszesito' });
    valaszok.forEach(v => {
      const l = szakaszLink(v.q);
      lista.append(el('li', { class: v.jo ? 'jo' : 'nemjo' }, el('span', { class: 'jel' }, v.jo ? 'correct' : (v.kapott > 0 ? 'partly' : 'wrong')), ' ', v.q.kerdes || v.q.allitas, l ? el('span', { class: 'kis' }, ' · ', l) : null));
    });
    tart.append(lista);
    tart.append(el('div', { class: 'gombok' }, el('button', { type: 'button', onclick: () => indit(false) }, 'New set of questions'),
      el('button', { type: 'button', class: 'masodlagos', onclick: () => indit(true) }, 'Practise with the full question bank (' + B.kerdesek.length + ')')));
  }

  function indit(osszes) {
    sor = sorsol(osszes); idx = 0; pont = 0; valaszok = [];
    $('#bevezeto').hidden = true;
    kerdesNezet();
    window.scrollTo(0, 0);
  }

  document.addEventListener('DOMContentLoaded', () => {
    const l = tarol.get(kulcs);
    $('#bevezeto').append(el('p', {}, 'Each start draws ' + Math.min(DB, B.kerdesek.length) + ' questions from the bank of ' + B.kerdesek.length +
      ', covering the sections of the chapter proportionally. After every answer you get an explanation and a link to the corresponding section of the textbook.' +
      (l != null ? ' Your best result so far: ' + l + '%.' : '')));
    $('#bevezeto').append(el('div', { class: 'gombok' }, el('button', { type: 'button', onclick: () => indit(false) }, 'Start the quiz'),
      el('button', { type: 'button', class: 'masodlagos', onclick: () => indit(true) }, 'Practise with the full question bank')));
  });
})();
