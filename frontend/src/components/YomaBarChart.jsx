import React from "react";
import {
  Chart as ChartJS,
  CategoryScale,
  LinearScale,
  BarElement,
  Title,
  Tooltip,
  Legend,
} from "chart.js";
import { Bar } from "react-chartjs-2";

ChartJS.register(CategoryScale, LinearScale, BarElement, Title, Tooltip, Legend);

export function YomaBarChart({
  title,
  daily,
  datasets,
  caption,
  showLegend = false,
}) {
  const labels = daily.map((d) => d.date);
  const startLabel = labels[0] || "";
  const endLabel = labels[labels.length - 1] || "";

  const data = {
    labels,
    datasets: datasets.map((ds) => ({
      label: ds.label,
      data: daily.map((d) => d[ds.key] ?? 0),
      backgroundColor: ds.color || "#c8102e",
      hoverBackgroundColor: ds.hoverColor || "#9f1224",
      borderRadius: 2,
      barPercentage: datasets.length > 1 ? 0.85 : 0.92,
      categoryPercentage: 0.85,
    })),
  };

  const options = {
    responsive: true,
    maintainAspectRatio: false,
    interaction: {
      mode: "index",
      intersect: false,
    },
    plugins: {
      legend: {
        display: showLegend,
        position: "top",
        align: "end",
        labels: {
          boxWidth: 12,
          boxHeight: 12,
          color: "#4b5563",
          font: { size: 12, family: "Inter, system-ui, sans-serif" },
        },
      },
      tooltip: {
        backgroundColor: "#1f2937",
        titleColor: "#ffffff",
        bodyColor: "#f9fafb",
        padding: 10,
        cornerRadius: 6,
      },
    },
    scales: {
      x: {
        grid: { display: false },
        border: { color: "#e5e7eb" },
        ticks: {
          color: "#6b7280",
          font: { size: 11 },
          maxRotation: 0,
          autoSkip: false,
          callback: (_val, idx) => {
            if (idx === 0) return startLabel;
            if (idx === labels.length - 1 && labels.length > 1) return endLabel;
            return "";
          },
        },
      },
      y: {
        beginAtZero: true,
        border: { display: false },
        grid: {
          color: "#f5f0f0",
        },
        ticks: {
          precision: 0,
          color: "#9ca3af",
          font: { size: 11 },
          maxTicksLimit: 4,
        },
      },
    },
  };

  return (
    <div className="yoma-panel">
      <h2 className="yoma-panel-title">{title}</h2>
      <div className="yoma-chart-box">
        <Bar data={data} options={options} />
      </div>
      {caption && <p className="yoma-caption">{caption}</p>}
    </div>
  );
}
