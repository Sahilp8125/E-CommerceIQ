(() => {
  const dashboard = document.getElementById("dashboard");
  const comparison = document.getElementById("comparison");
  if (!dashboard && !comparison) return;
  const locale = document.documentElement.lang || "en";
  const colors = ["#3157de", "#17a899", "#7895f4", "#edaa48", "#a381e3", "#ed7c8d", "#46a7d5", "#9eab4f"];
  function categoryColor(dimension, value) {
    const field = form.elements.namedItem(dimension);
    const values = field?.options
      ? Array.from(field.options).map(option => option.value).filter(Boolean) : [];
    const index = values.indexOf(String(value));
    if (index >= 0) return colors[index % colors.length];
    let hash = 0;
    for (const character of String(value)) hash = (hash * 31 + character.codePointAt(0)) >>> 0;
    return colors[hash % colors.length];
  }
  const icons = { sales: "currency-rupee", orders: "receipt", profit: "graph-up-arrow", margin: "pie-chart",
    units: "boxes", purchases: "cart3", cogs: "calculator", loss: "graph-down-arrow", discount: "percent",
    aov: "bag-check", customers: "people", products: "box-seam", shipping: "truck", growth: "activity" };
  const moneyKeys = new Set(["sales", "profit", "loss", "aov", "shipping", "purchases", "value", "unit_cost"]);

  function el(tag, css, text) {
    const node = document.createElement(tag);
    if (css) node.className = css;
    if (text !== undefined) node.textContent = text;
    return node;
  }
  function icon(name) {
    const node = el("i", "bi bi-" + name);
    node.setAttribute("aria-hidden", "true");
    return node;
  }
  function number(value, type, currency) {
    if (value == null) return "N/A";
    const decimals = currency === "INR" || Math.abs(value) < 100 ? 2 : 0;
    if (type === "percent") return new Intl.NumberFormat(locale, {maximumFractionDigits: 1}).format(value) + "%";
    if (type === "days") return new Intl.NumberFormat(locale, {maximumFractionDigits: 1}).format(value) + " days";
    if (type === "money") {
      try { return new Intl.NumberFormat(currency === "INR" ? "en-IN" : locale, {style: "currency", currency, maximumFractionDigits: decimals,
        minimumFractionDigits: decimals}).format(value); } catch (_) {}
    }
    return new Intl.NumberFormat(locale, {maximumFractionDigits: 2}).format(value);
  }
  function safeText(value) {
    return typeof value === "string" ? value.replaceAll("&", "&amp;").replaceAll("<", "&lt;").replaceAll(">", "&gt;") : value;
  }
  const current = dashboard || comparison;
  const form = current.querySelector("form");
  let data, inFlight, expanded = false;
  let chartInstances = [];
  function params() {
    const result = new URLSearchParams();
    for (const [key, value] of new FormData(form)) if (value) result.append(key, value);
    if (comparison && !result.has("companies")) result.set("companies", "");
    return result;
  }
  async function load(silent = false) {
    const notice = current.querySelector('[role="alert"]');
    const query = params();
    if (comparison && query.getAll("companies").filter(Boolean).length < 2) {
      notice.textContent = "Select at least two companies.";
      notice.hidden = false;
      return;
    }
    inFlight?.abort();
    inFlight = new AbortController();
    const signal = inFlight.signal;
    const loadingDone = silent ? () => {} : window.pageLoading?.begin() || (() => {});
    notice.hidden = true;
    current.setAttribute("aria-busy", "true");
    const apply = form.querySelector('button[type="submit"]');
    apply.disabled = true;
    try {
      const response = await fetch(current.dataset.api + "?" + query, {signal, headers: {"Accept":"application/json"}});
      const result = await response.json();
      if (!response.ok) throw new Error(result.error || "Unable to load analytics.");
      data = result;
      if (dashboard) {
        const report = document.getElementById("dashboard-report");
        if (report) report.href = new URL(report.href, location).pathname + "?" + query;
        for (const link of document.querySelectorAll("[data-analytics-nav]")) {
          link.href = new URL(link.href, location).pathname + "?" + query;
        }
        window.history.replaceState(null, "", location.pathname + "?" + query);
        renderDashboard();
      } else {
        const report = document.getElementById("comparison-report");
        report.href = new URL(report.href, location).pathname + "?" + query;
        renderComparison();
      }
    } catch (error) {
      if (error.name !== "AbortError") {
        notice.textContent = error.message;
        notice.hidden = false;
      }
    } finally {
      loadingDone();
      if (!signal.aborted) {
        current.removeAttribute("aria-busy");
        apply.disabled = false;
      }
    }
  }
  form.addEventListener("submit", event => {
    event.preventDefault();
    load();
  });
  form.addEventListener("filters:reset", load);
  document.getElementById("extended-kpis")?.addEventListener("click", event => {
    expanded = !expanded;
    event.currentTarget.setAttribute("aria-expanded", String(expanded));
    event.currentTarget.querySelector("span").textContent = expanded ? "Fewer metrics" : "All metrics";
    event.currentTarget.lastElementChild.className = "bi bi-chevron-" + (expanded ? "up" : "down");
    if (data) renderKpis();
  });
  document.addEventListener("commerceiq:theme", () => {
    if (data) dashboard ? renderDashboard() : renderComparison();
  });

  function renderKpis() {
    const target = document.getElementById("kpi-grid");
    chartInstances.forEach(item => item.destroy());
    chartInstances = [];
    target.replaceChildren();
    const limit = dashboard.dataset.view === "executive" && !expanded ? 4 : data.cards.length;
    for (const item of data.cards.slice(0, limit)) {
      const card = el("article", "kpi-card panel");
      const top = el("div", "kpi-top");
      const itemIcon = el("span", "kpi-icon");
      itemIcon.append(icon(icons[item.key] || "activity"));
      const info = el("span", "kpi-help");
      info.tabIndex = 0;
      info.title = item.definition;
      info.setAttribute("aria-label", item.definition);
      info.append(icon("info-circle"));
      top.append(itemIcon, info);
      const value = el("div", "kpi-value", number(item.value, item.format, data.currency));
      if (item.key === "profit" && item.value != null) value.classList.add(item.value < 0 ? "text-danger" : "text-success");
      const foot = el("div", "kpi-footer");
      if (item.change != null) {
        const change = el("span", "kpi-change" + (item.change < 0 ? " negative" : ""), (item.change >= 0 ? "+" : "") + number(item.change, "percent"));
        foot.append(change, el("span", "", "vs prior period"));
      } else if (item.value == null) {
        foot.textContent = "Data unavailable";
      } else {
        foot.textContent = item.key === "profit" && data.coverage.reported === data.coverage.profit ? "Reported profit" : "Selected period";
      }
      card.append(top, el("span", "kpi-label", item.label), value, foot);
      target.append(card);
      const values = item.key === "sales" && data.charts[0]?.series[0]?.values;
      if (window.Chart && values && values.filter(value => value != null).length > 2) {
        const wrap = el("div", "kpi-mini");
        const canvas = el("canvas");
        canvas.setAttribute("aria-hidden", "true");
        wrap.append(canvas);
        card.append(wrap);
        const recent = values.slice(-12);
        chartInstances.push(new Chart(canvas, {
          type:"line", data:{labels:recent.map((_, index) => index),
            datasets:[{data:recent,borderColor:"#5277f0",borderWidth:1.5,pointRadius:0,tension:.32}]},
          options:{responsive:true,maintainAspectRatio:false,animation:false,events:[],
            plugins:{legend:{display:false},tooltip:{enabled:false}},scales:{x:{display:false},y:{display:false}}}
        }));
      }
    }
  }
  function plot(target, chart, currency) {
    const card = el("article", "chart-card panel");
    const header = el("div", "chart-header");
    const title = el("div");
    title.append(el("h2", "", chart.title));
    const style = chart.style;
    if (chart.dimension && style !== "geo") title.append(el("p", "", "Select a value to filter"));
    const btn = el("button", "icon-btn");
    btn.type = "button";
    btn.append(icon("download"));
    btn.title = "Download chart";
    btn.setAttribute("aria-label", "Download " + chart.title);
    header.append(title, btn);
    const frame = el("div", "chart-frame");
    frame.setAttribute("role", "img");
    frame.setAttribute("aria-label", chart.title);
    card.append(header, frame);
    target.append(card);
    const series = chart.series.filter(row => row.values.some(value => value != null));
    if (!series.length || window.Plotly === undefined) {
      btn.hidden = true;
      frame.classList.add("with-empty");
      frame.append(icon("bar-chart"), el("span", "", !series.length ? "No matching data" : "Chart library unavailable"));
      return;
    }
    const css = getComputedStyle(document.documentElement);
    const font = css.getPropertyValue("--muted").trim();
    const grid = css.getPropertyValue("--line").trim();
    const surface = css.getPropertyValue("--surface").trim();
    const fill = document.documentElement.dataset.theme === "dark" ? "rgba(93,128,255,.20)" : "rgba(62,102,246,.12)";
    const traces = [];
    const horizontal = style === "bar" && series[0].labels.some(label => String(label).length > 10);
    for (let i = 0; i < series.length; i++) {
      const row = series[i];
      const labels = row.labels.map(safeText);
      const formatted = row.values.map(value => number(value, chart.format, currency));
      const common = {name:safeText(row.name), customdata:row.filters?.map((filter, j) => [filter, formatted[j]]) || formatted.map(text => [null, text])};
      const color = colors[i % colors.length];
      const valueTip = "%{customdata[1]}<extra>%{fullData.name}</extra>";
      if (style === "donut") {
        traces.push({...common, type:"pie", labels, values:row.values, hole:.69, sort:false,
          marker:{colors:row.labels.map((label, index) => categoryColor(chart.dimension,
            row.filters?.[index] ?? label)), line:{color:surface,width:3}},
          textinfo:"none", hovertemplate:"%{label}<br>" + valueTip});
      } else if (style === "geo") {
        traces.push({...common,type:"choropleth", locationmode:"country names",locations:labels,z:row.values,
          colorscale:[[0,"#c7d6ff"],[1,"#294ed1"]], showscale:false,
          marker:{line:{color:surface,width:.6}},hovertemplate:"%{location}<br>" + valueTip});
      } else if (style === "treemap") {
        traces.push({...common, type:"treemap", labels, parents:labels.map(() => ""), values:row.values,
          marker:{colors:row.labels.map((label, index) => categoryColor(chart.dimension,
            row.filters?.[index] ?? label))}, hovertemplate:"%{label}<br>" + valueTip});
      } else if (style === "heatmap") {
        if (i === 0) traces.push({type:"heatmap", x:labels, y:series.map(one => safeText(one.name)),
          z:series.map(one => one.values), colorscale:[[0,"#dfe8ff"],[1,"#2448cb"]], showscale:false,
          hovertemplate:"Year %{y}<br>Month %{x}<br>%{z:,.2f}<extra></extra>"});
      } else if (["line", "area", "scatter"].includes(style)) {
        traces.push({...common, type:"scatter", x:labels, y:row.values,
          mode:style === "scatter" ? "markers" : "lines+markers", line:{color,width:2.5,shape:style !== "scatter" ? "spline" : "linear"},
          marker:{color,size:style === "scatter" ? 6 : row.values.length > 75 ? 0 : 4,opacity:style === "scatter" ? .64 : 1},
          fill:style === "area" || (style === "line" && i === 0 && series.length === 1) ? "tozeroy" : "none",
          fillcolor:fill, hovertemplate:"%{x}<br>" + valueTip});
      } else {
        traces.push({...common, type:"bar", x:horizontal ? row.values : labels, y:horizontal ? labels : row.values,
          orientation:horizontal ? "h" : "v", marker:{color,line:{width:0}},
          hovertemplate:(horizontal ? "%{y}" : "%{x}") + "<br>" + valueTip});
      }
    }
    const legend = series.length > 1 || style === "donut";
    const margin = style === "donut" ? {l:14,r:14,t:13,b:22} :
      {l:horizontal ? 14 : 58,r:18,t:16,b:legend ? 58 : 46};
    const layout = {
      autosize:true, paper_bgcolor:"transparent",plot_bgcolor:"transparent",
      font:{family:"Inter, Segoe UI, sans-serif",size:10,color:font}, margin,
      showlegend:legend,barmode:style === "stack" ? "stack" : "group",bargap:.28,
      dragmode:false,
      legend:{orientation:"h", x:.5, xanchor:"center", y:-.18, yanchor:"top",font:{size:10}},
      xaxis:{fixedrange:true,gridcolor:style === "scatter" || horizontal ? grid : "transparent",zerolinecolor:grid,
        tickangle:style === "bar" && !horizontal ? -20 : 0,nticks:10,automargin:true},
      yaxis:{fixedrange:true,gridcolor:horizontal ? "transparent" : grid,zerolinecolor:grid,tickformat:"~s",
        autorange:horizontal ? "reversed" : true,nticks:6,automargin:true},
      hoverlabel:{bgcolor:surface,font:{color:font}},
    };
    if (style === "geo") {
      layout.margin = {l:4,r:4,t:8,b:10};
      layout.geo = {projection:{type:"natural earth"},showframe:false,showcoastlines:false,
        showcountries:true,countrycolor:grid,showland:true,landcolor:grid,bgcolor:"transparent"};
    } else if (style === "donut") {
      layout.legend.y = -.07;
      layout.annotations = [{text:"Sales mix", x:.5,y:.5, showarrow:false, font:{size:11,color:font}}];
      if (chart.format === "number") layout.annotations[0].text = chart.title.includes("Customer") ? "Customers" : "Orders";
    }
    Plotly.newPlot(frame, traces, layout, {responsive:true,displaylogo:false,displayModeBar:false,
      scrollZoom:false,doubleClick:false,showAxisDragHandles:false,showAxisRangeEntryBoxes:false,
      staticPlot:style === "geo",
      topojsonURL:dashboard?.dataset.geoAssets || "/static/vendor/"}).then(() => {
      function selectValue(point, traceIndex = 0) {
        const index = point.pointNumber ?? point.pointIndex;
        const trace = traces[point.curveNumber ?? traceIndex];
        const filter = trace?.customdata?.[index]?.[0] ??
          (Array.isArray(point.customdata) ? point.customdata[0] : point.customdata);
        const field = form.elements.namedItem(chart.dimension);
        if (field && filter != null) {
          if (field.tagName === "SELECT" && !Array.from(field.options).some(option => option.value === filter)) {
            field.add(new Option(filter, filter));
          }
          field.value = field.value === filter ? "" : filter;
          load();
        }
      }
      if (chart.dimension && style !== "geo") {
        frame.on("plotly_click", event => {
          if (style !== "treemap") selectValue(event.points[0]);
        });
        if (style === "donut") {
          frame.on("plotly_legendclick", event => {
            selectValue({pointNumber:event.label === undefined ? event.curveNumber :
              traces[0].labels.indexOf(safeText(event.label)), curveNumber:0});
            return false;
          });
          frame.on("plotly_legenddoubleclick", () => false);
        }
        if (style === "treemap") frame.on("plotly_treemapclick", event => {
          selectValue(event.points[0]);
          return false;
        });
      }
    });
    btn.addEventListener("click", () => Plotly.downloadImage(frame, {
      filename:"commerceiq-" + chart.title.toLowerCase().replace(/[^a-z0-9]+/g,"-"),format:"png",scale:2
    }));
  }
  function table(target, pairs, rows, render) {
    if (window.DataTable?.isDataTable(target)) new DataTable(target).destroy();
    const head = el("tr");
    for (const [, label] of pairs) {
      const th = el("th", "", label);
      th.scope = "col";
      head.append(th);
    }
    target.tHead.replaceChildren(head);
    const fragment = document.createDocumentFragment();
    if (!rows.length) {
      const tr = el("tr");
      const td = el("td", "text-secondary", "No matching data.");
      td.colSpan = pairs.length;
      tr.append(td);
      fragment.append(tr);
    }
    for (const row of rows) {
      const tr = el("tr");
      for (const [key] of pairs) {
        const td = el("td", "", render(row, key));
        if (typeof row[key] === "number" || row[key] == null) td.dataset.order = row[key] ?? "";
        tr.append(td);
      }
      fragment.append(tr);
    }
    target.tBodies[0].replaceChildren(fragment);
    if (window.DataTable && rows.length) {
      new DataTable(target, {autoWidth:false, order:[], searching:false, paging:rows.length > 15,
        pageLength:15, lengthChange:false, info:false, layout:{topStart:null,topEnd:null,bottomStart:null,
          bottomEnd:rows.length > 15 ? "paging" : null}});
    }
  }
  function clearPlots(target) {
    if (window.Plotly) target.querySelectorAll(".js-plotly-plot").forEach(node => Plotly.purge(node));
    target.replaceChildren();
  }
  function renderDashboard() {
    renderKpis();
    const coverage = data.coverage;
    const dateText = value => {
      if (!value) return "";
      const day = new Date(value);
      return isNaN(day) ? value : new Intl.DateTimeFormat(locale, {dateStyle:"medium", timeZone:"UTC"}).format(day);
    };
    document.getElementById("reporting-coverage").textContent = coverage.from_date
      ? dateText(coverage.from_date) + " – " + dateText(coverage.to_date) + " · " + data.currency
      : "No sales records in this reporting period";
    const notices = [];
    if (coverage.orders && !coverage.known_status) notices.push("Order status unavailable. Sales use reported values.");
    if (coverage.profit && coverage.profit < coverage.recognized) notices.push("Profit covers " + number(coverage.profit) + " of " + number(coverage.recognized) + " recognized lines.");
    if (coverage.profit > coverage.reported) notices.push(number(coverage.profit - coverage.reported) + " lines use calculated profit.");
    const banner = document.getElementById("insight-banner");
    banner.hidden = !notices.length;
    banner.replaceChildren(icon("info-circle"), el("span", "", notices.join(" ")));
    const canvas = document.getElementById("chart-grid");
    clearPlots(canvas);
    canvas.classList.toggle("executive-grid", dashboard.dataset.view === "executive");
    for (const chart of data.charts) plot(canvas, chart, data.currency);
    const summary = document.getElementById("analytics-table");
    summary.hidden = !data.table_kind;
    if (data.table_kind) {
      const labels = data.table_kind === "p:product"
        ? [["label","Product"],["value","Expenditure"],["units","Units"],["unit_cost","Average unit cost"],["orders","Purchases"]]
        : [["label",data.table_kind === "period" ? "Period" : data.table_kind.replaceAll("_"," ")],["sales","Sales"],["profit","Profit"],
           ["units","Units"],["orders","Orders"],["margin","Margin"],["aov","Avg. order value"]];
      if (data.table_kind === "product") labels.push(["discount","Avg. discount"],["shipping","Shipping"]);
      if (data.table_kind === "customer") labels.push(["rating","Avg. rating"]);
      table(summary.querySelector("table"), labels, data.table, (row, key) => key === "label" ? row.label :
        number(row[key], moneyKeys.has(key) ? "money" : ["margin","discount"].includes(key) ? "percent" : "number", data.currency));
    }
    const area = document.getElementById("insight-section");
    const entries = document.getElementById("insight-grid");
    area.hidden = dashboard.dataset.view !== "insights" && !data.insights.length;
    entries.replaceChildren();
    if (!data.insights.length) entries.append(el("p","text-secondary","No matching data for insights."));
    for (const item of data.insights) {
      const article = el("article", "insight-card panel");
      article.append(icon("lightbulb"), el("h3","",item.title), el("p","",item.observation),
        el("small","",item.period));
      if (item.recommendation) article.append(el("p","recommendation","Suggested action · " + item.recommendation));
      entries.append(article);
    }
    const cta = document.getElementById("purchase-cta");
    if (cta) cta.hidden = data.metrics.purchases != null;
  }
  function renderComparison() {
    const rows = data.companies;
    const currencies = new Set(rows.map(row => row.currency));
    const grid = document.getElementById("comparison-charts");
    clearPlots(grid);
    for (const currency of currencies) {
      const same = rows.filter(row => row.currency === currency);
      const labels = same.map(row => row.name);
      plot(grid, {title:"Sales, purchases and profit · " + currency, style:"group",format:"money",series:[
        {name:"Sales",labels,values:same.map(row => row.sales)},
        {name:"Purchases",labels,values:same.map(row => row.purchases)},
        {name:"Profit",labels,values:same.map(row => row.profit)},
      ]}, currency);
    }
    plot(grid, {title:"Order volume and units",style:"group",format:"number",series:[
      {name:"Orders",labels:rows.map(row => row.name),values:rows.map(row => row.orders)},
      {name:"Units",labels:rows.map(row => row.name),values:rows.map(row => row.units)}
    ]}, "");
    table(document.getElementById("comparison-table"), [
      ["name","Company"],["currency","Currency"],["sales_rank","Sales rank"],["sales","Sales"],["orders","Orders"],["profit","Profit"],
      ["loss","Loss"],["purchases","Purchases"],["margin","Margin"],["growth","Growth"],["products","Products"],["units","Units"],
      ["aov","Avg. order"],["shipping","Shipping"],["discount","Discount"],["categories","Leading categories"],["coverage","Coverage"]
    ], rows, (row, key) => {
      if (key === "name") return row.name;
      if (key === "currency") return row.currency;
      if (key === "categories") return row.top_categories.join(", ") || "N/A";
      if (key === "coverage") return row.coverage_from ? new Date(row.coverage_from).toISOString().slice(0,10) + " to " +
        new Date(row.coverage_to).toISOString().slice(0,10) : "N/A";
      return number(row[key], moneyKeys.has(key) ? "money" : ["margin","growth","discount"].includes(key) ? "percent" : "number", row.currency);
    });
  }
  load();
  window.setInterval(() => {
    if (document.hidden || current.getAttribute("aria-busy") === "true") return;
    const active = document.activeElement;
    if (active?.matches("input, select, textarea")) return;
    load(true);
  }, 5000);
  document.addEventListener("visibilitychange", () => {
    if (!document.hidden && current.getAttribute("aria-busy") !== "true") load(true);
  });
})();
