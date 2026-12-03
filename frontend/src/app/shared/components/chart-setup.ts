import { BarController, BarElement, CategoryScale, Chart, Filler, Legend, LinearScale, LineController, LineElement, PointElement, Tooltip } from 'chart.js';

/** On n'enregistre que les éléments de Chart.js réellement utilisés : le bundle reste petit. */
let registered = false;
export function registerCharts(): void {
  if (!registered) {
    Chart.register(BarController, BarElement, LineController, LineElement, PointElement, CategoryScale, LinearScale, Tooltip, Legend, Filler);
    registered = true;
  }
}
