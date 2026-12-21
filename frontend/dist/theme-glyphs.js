'use strict';
(() => {
  // Only owned, abstract product symbols. Never touch native files, browser
  // logos, titlebar controls or any glyph chosen by an external asset.
  const svg = 'http://www.w3.org/2000/svg';
  const geometry = {
    library:[
      'M4 5h16v14H4zM12 7v7m-3-3 3 3 3-3m-7 5h8',
      'M5 4h14l2 2v12l-2 2H5l-2-2V6zM12 7v8m-3-3 3 3 3-3',
      'M4 6h16M4 10v9h16v-9M12 9v6m-2-2 2 2 2-2',
      'M4 8q0-4 4-4h8q4 0 4 4v8q0 4-4 4H8q-4 0-4-4zM12 8v7m-3-3 3 3 3-3',
      'M3 5h18v14H3zM6 8l3 3-3 3m6 1h5M12 8h5',
      'M3 7v12h18V7M12 4v10m-3-3 3 3 3-3'
    ],
    queue:[
      'M4 5h16M4 11h12M4 17h8m4-2 4 3-4 3',
      'M3 5h18l-2 2H5zM4 11h12M4 17h7m5-2 4 3-4 3',
      'M7 5h13M7 12h10M7 19h8M3 5h.2M3 12h.2M3 19h.2',
      'M4 6q0-1 1-1h14M4 12q0-1 1-1h11M4 18q0-1 1-1h8m3-2 3 3-3 3',
      'M3 5h3v3H3zM3 11h3v3H3zM3 17h3v3H3zM9 6h12M9 12h9M9 18h6',
      'M4 6h16M4 12h16M4 18h16'
    ],
    download:[
      'M12 3v12m-5-5 5 5 5-5M4 17v4h16v-4',
      'M12 3v11m-5-5 5 5 5-5M3 17l3 4h12l3-4',
      'M12 3v12m-4-4 4 4 4-4M5 20h14',
      'M12 4v11m-4-4 4 4 4-4M4 17v1q0 3 3 3h10q3 0 3-3v-1',
      'M12 3v12m-4-4v1h1v1h1v1h1v1h2v-1h1v-1h1v-1h1v-1M4 17v4h16v-4',
      'M12 4v11m-4-4 4 4 4-4M4 20h16'
    ],
    complete:[
      'M5 12l4 4L19 6',
      'M3 12l5 5L21 5M3 20h18',
      'M5 12l4 4L19 6M5 20h14',
      'M5 12l3.2 3.2q.8.8 1.6 0L19 6',
      'M4 12h2v2h2v2h2v-2h2v-2h2v-2h2V8h2V6h2',
      'M5 13l4 4 10-10'
    ],
    alert:[
      'M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18zm0 4v6m0 4h.1',
      'M8 3h8l5 5v8l-5 5H8l-5-5V8zM12 7v6m0 4h.1',
      'M12 4 3 20h18zM12 10v4m0 3h.1',
      'M8 4h8q4 0 4 4v8q0 4-4 4H8q-4 0-4-4V8q0-4 4-4zm4 4v5m0 3h.1',
      'M3 3h18v18H3zM12 7v6m0 4h.1',
      'M12 4 3 20h18zM12 10v3m0 3h.1'
    ]
  };
  const names = ['classic','cinema','light','cute','matrix','black'];
  const aliases = {library:['i-download-library'], queue:['i-queue'], download:['i-download'],
                   complete:['i-check'], alert:['i-alert']};
  const empty = ['M4 15h5l2 2h2l2-2h5v5H4z','M3 14h6l2 2h2l2-2h6l-2 6H5z',
                 'M4 14h5l2 2h2l2-2h5v5H4z','M4 15h5l2 2h2l2-2h5v3q0 2-2 2H6q-2 0-2-2z',
                 'M3 14h6v2h6v-2h6v6H3z','M4 14v6h16v-6m-16 0h5l2 2h2l2-2h5'];
  const emptySymbol = document.getElementById('i-nova-empty');
  let previous;
  function paint() {
    const current = names.indexOf(document.documentElement.dataset.theme);
    const i = current < 0 ? 0 : current;
    if (i === previous) return;
    previous = i;
    for (const [family, ids] of Object.entries(aliases)) for (const id of ids) {
      const symbol = document.getElementById(id);
      if (!symbol) continue;
      const path = document.createElementNS(svg,'path');
      path.setAttribute('d',geometry[family][i]);
      symbol.replaceChildren(path);
    }
    if (emptySymbol) {
      const path = document.createElementNS(svg,'path');
      path.setAttribute('d',empty[i]);
      emptySymbol.replaceChildren(path);
    }
  }
  paint();
  new MutationObserver(paint).observe(document.documentElement,{attributes:true,attributeFilter:['data-theme']});
})();
