import createPlotlyComponent from "react-plotly.js/factory";
// @ts-expect-error - bundle ships without types
import Plotly from "plotly.js-basic-dist-min";
import type { Data, Layout } from "plotly.js";

const PlotlyChart = createPlotlyComponent(Plotly);

const base: Partial<Layout> = {
  paper_bgcolor: "rgba(0,0,0,0)",
  plot_bgcolor: "rgba(0,0,0,0)",
  font: { color: "#d4d4dc", size: 12 },
  margin: { l: 52, r: 16, t: 24, b: 44 },
  xaxis: { gridcolor: "#23232d", zerolinecolor: "#2a2a35" },
  yaxis: { gridcolor: "#23232d", zerolinecolor: "#2a2a35" },
  legend: { orientation: "h", y: -0.25 },
  hovermode: "x unified",
};

export function Plot({ data, layout, height = 320 }: { data: Data[]; layout?: Partial<Layout>; height?: number }) {
  const merged: Partial<Layout> = {
    ...base,
    ...layout,
    xaxis: { ...base.xaxis, ...layout?.xaxis },
    yaxis: { ...base.yaxis, ...layout?.yaxis },
  };
  return (
    <PlotlyChart
      data={data}
      layout={merged}
      config={{ displaylogo: false, responsive: true }}
      useResizeHandler
      style={{ width: "100%", height }}
    />
  );
}
