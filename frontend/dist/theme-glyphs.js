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
      'M3 5h18v14H3zM6 8h12M6 12h12M6 16h8',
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
    active:[
      'M12 3v12m-5-5 5 5 5-5M4 17v4h16v-4',
      'M12 3v12m-5-5 5 5 5-5M3 17l3 4h12l3-4',
      'M12 3v12m-4-4 4 4 4-4M5 20h14',
      'M12 4v11m-4-4 4 4 4-4M4 17v1q0 3 3 3h10q3 0 3-3v-1',
      'M12 3v12m-4-4v1h1v1h1v1h1v1h2v-1h1v-1h1v-1h1v-1M4 17v4h16v-4',
      'M12 4v11m-4-4 4 4 4-4M4 20h16'
    ],
    update:[
      'M20 5v5h-5m5 0A8 8 0 0 0 5 8M4 19v-5h5m-5 0a8 8 0 0 0 15 2',
      'M20 4v6h-6m6 0-5-5H8L4 9m0 11v-6h6m-6 0 5 5h7l4-4',
      'M19 5v5h-5m5 0a7.5 7.5 0 0 0-14-2M5 19v-5h5m-5 0a7.5 7.5 0 0 0 14 2',
      'M20 6v5h-5m5 0a8 8 0 0 0-15-3M4 18v-5h5m-5 0a8 8 0 0 0 15 3',
      'M20 4v6h-6m6 0V7h-3V4H7v3H4m0 13v-6h6m-6 0v3h3v3h10v-3h3',
      'M20 5v5h-5m5 0a8 8 0 0 0-14-3M4 19v-5h5m-5 0a8 8 0 0 0 14 3'
    ],
    complete:[
      'M5 12l4 4L19 6',
      'M3 12l5 5L21 5M3 20h18',
      'M5 12l4 4L19 6M5 20h14',
      'M5 12l3.2 3.2q.8.8 1.6 0L19 6',
      'M4 12h2v2h2v2h2v-2h2v-2h2v-2h2V8h2V6h2',
      'M5 13l4 4 10-10'
    ],
    settings:[
      'M4 6h16M4 12h16M4 18h16M8 4v4m8 2v4m-6 2v4',
      'M3 5h18M3 12h18M3 19h18M7 3v4m10 3v4M9 17v4',
      'M5 6h14M5 12h14M5 18h14M9 4v4m6 2v4m-4 2v4',
      'M5 6h14M5 12h14M5 18h14M9 6a1 1 0 1 0-2 0 1 1 0 1 0 2 0zm8 6a1 1 0 1 0-2 0 1 1 0 1 0 2 0zm-5 6a1 1 0 1 0-2 0 1 1 0 1 0 2 0z',
      'M3 6h4m4 0h10M3 12h11m4 0h3M3 18h6m4 0h8M7 4h4v4H7zm7 6h4v4h-4zm-5 6h4v4H9z',
      'M6 6h12m-12 6h12M6 18h12M8 4v4m8 2v4m-5 2v4'
    ],
    network:[
      'M9 3h6v5H9zM3 16h6v5H3zM15 16h6v5h-6zM12 8v4M6 16v-4h12v4',
      'M10 3h4l2 2-2 3h-4L8 5zM4 16h4l2 2-2 3H4l-2-3zm12 0h4l2 2-2 3h-4l-2-3zm-4-8v4M6 16v-4h12v4',
      'M12 4v6M6 17v-5h12v5M10 4h4m-10 15h4m8 0h4',
      'M9 6a3 3 0 1 1 6 0 3 3 0 1 1-6 0zm-6 12a3 3 0 1 1 6 0 3 3 0 1 1-6 0zm12 0a3 3 0 1 1 6 0 3 3 0 1 1-6 0zm-3-9v3M6 15v-3h12v3',
      'M9 3h6v6H9zM3 16h6v5H3zM15 16h6v5h-6zM12 9v4M6 16v-3h12v3',
      'M12 4v7M6 19v-8h12v8M10 4h4M4 19h4m8 0h4'
    ],
    clock:[
      'M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18zm0 4v5l4 2',
      'M8 3h8l5 5v8l-5 5H8l-5-5V8zM12 7v5l4 2',
      'M12 4a8 8 0 1 0 0 16 8 8 0 0 0 0-16zm0 4v4l3 2',
      'M8 4h8q4 0 4 4v8q0 4-4 4H8q-4 0-4-4V8q0-4 4-4zm4 4v4l3 2',
      'M7 3h10v2h2v2h2v10h-2v2h-2v2H7v-2H5v-2H3V7h2V5h2zM12 7v5h4',
      'M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18zm0 5v4h4'
    ],
    folder:[
      'M3 6h7l2 3h9v11H3z',
      'M3 6h6l3 3h7l2 2v7l-2 2H3z',
      'M4 7h6l2 2h8v10H4z',
      'M4 8q0-2 2-2h3l3 3h6q2 0 2 2v6q0 2-2 2H6q-2 0-2-2z',
      'M3 6h7v2h2v2h9v10H3zM6 16h6',
      'M4 7h6l2 2h8v10H4zM4 12h16'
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
                   active:['i-active'], update:['i-update'], complete:['i-check'], alert:['i-alert'],
                   settings:['i-settings'], network:['i-network'], clock:['i-clock'], folder:['i-folder']};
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
  // These two controls specifically add a URL; ordinary Create/Add controls
  // keep their standard plus symbol.
  for (const use of document.querySelectorAll('#new-download svg use,.app-menu [data-command="add"] svg use')) {
    use.setAttribute('href','#i-link');
  }
  paint();
  new MutationObserver(paint).observe(document.documentElement,{attributes:true,attributeFilter:['data-theme']});
})();
