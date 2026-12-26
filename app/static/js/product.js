(() => {
  const canvas = document.getElementById("product-trend");
  const rows = JSON.parse(document.getElementById("product-trend-data").textContent);
  let chart;
  function draw() {
    chart?.destroy();
    const style = getComputedStyle(document.documentElement);
    const text = style.getPropertyValue("--muted").trim();
    const grid = style.getPropertyValue("--line").trim();
    chart = new Chart(canvas, {
      type: "line",
      data: {
        labels: rows.map(row => row.month),
        datasets: [
          {label:"Sales",data:rows.map(row => row.sales),borderColor:"#5277f0",backgroundColor:"#5277f0",tension:.24},
          {label:"Profit",data:rows.map(row => row.profit),borderColor:"#17a899",backgroundColor:"#17a899",tension:.24}
        ]
      },
      options: {
        responsive:true, maintainAspectRatio:false, animation:false, interaction:{mode:"index",intersect:false},
        plugins:{legend:{labels:{color:text}}},
        scales:{x:{ticks:{color:text},grid:{color:grid}},y:{ticks:{color:text},grid:{color:grid}}}
      }
    });
  }
  draw();
  document.addEventListener("commerceiq:theme", draw);
})();
