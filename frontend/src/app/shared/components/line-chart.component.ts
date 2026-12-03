import { AfterViewInit, Component, ElementRef, Input, OnChanges, OnDestroy, ViewChild } from '@angular/core';
import { NgIf, NgStyle } from '@angular/common';
import { Chart, ChartConfiguration } from 'chart.js';
import { ChartSeries, fullLabel, LabelFormat, shortLabel } from './chart-types';
import { registerCharts } from './chart-setup';

/**
 * Courbes (Chart.js). Cycle de vie utilisé :
 * - ngAfterViewInit : le <canvas> existe, on crée le graphique ;
 * - ngOnChanges     : les @Input ont changé (nouvelles données), on le recrée ;
 * - ngOnDestroy     : on libère le graphique en quittant la page (sinon fuite mémoire).
 * Les valeurs `null` laissent un trou (spanGaps: false) : une mesure manquante n'est jamais dessinée comme un zéro.
 */
@Component({
  selector: 'app-line-chart',
  imports: [NgStyle, NgIf],
  template: `
    <div class="box" [ngStyle]="{ height: height + 'px' }">
      <canvas #canvas role="img" [attr.aria-label]="ariaLabel"></canvas>
      <div class="empty muted" *ngIf="labels.length === 0">Aucune mesure sur cette période.</div>
    </div>
  `,
  styles: [`
    .box { position: relative; width: 100%; }
    .empty { position: absolute; inset: 0; display: flex; align-items: center; justify-content: center; background: rgba(255,255,255,0.85); }
  `],
})
export class LineChartComponent implements AfterViewInit, OnChanges, OnDestroy {
  @ViewChild('canvas') canvas!: ElementRef<HTMLCanvasElement>;
  @Input() labels: string[] = [];
  @Input() series: ChartSeries[] = [];
  @Input() labelFormat: LabelFormat = 'day';
  @Input() yTitle = '';
  @Input() y2Title = '';
  @Input() height = 280;
  @Input() ariaLabel = 'Graphique en courbes';

  private chart?: Chart;
  private viewReady = false;

  ngAfterViewInit(): void {
    this.viewReady = true;
    this.render();
  }

  ngOnChanges(): void {
    if (this.viewReady) {
      this.render();
    }
  }

  ngOnDestroy(): void {
    this.chart?.destroy();
  }

  private render(): void {
    this.chart?.destroy();
    this.chart = undefined;
    const context = this.canvas.nativeElement.getContext('2d');
    if (!context || this.labels.length === 0) {
      return;
    }
    registerCharts();
    const hasRightAxis = this.series.some((s) => s.axis === 'right');
    const configuration: ChartConfiguration<'line'> = {
      type: 'line',
      data: {
        labels: this.labels,
        datasets: this.series.map((s) => ({
          label: s.label,
          data: s.data,
          borderColor: s.color,
          backgroundColor: s.fill ? `${s.color}33` : s.color,
          fill: s.fill ?? false,
          borderWidth: s.width ?? 1.5,
          borderDash: s.dashed ? [6, 4] : [],
          pointRadius: s.points ? 2.5 : 0,
          pointHitRadius: 6,
          tension: 0,
          spanGaps: false,
          yAxisID: s.axis === 'right' ? 'y2' : 'y',
        })),
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        animation: false,
        interaction: { mode: 'index', intersect: false },
        plugins: {
          legend: { position: 'bottom', labels: { boxWidth: 14 } },
          tooltip: { callbacks: { title: (items) => fullLabel(items[0]?.label ?? '') } },
        },
        scales: {
          x: {
            ticks: {
              maxTicksLimit: 10,
              maxRotation: 0,
              callback: (value) => shortLabel(this.labels[Number(value)] ?? '', this.labelFormat),
            },
            grid: { display: false },
          },
          y: { title: { display: !!this.yTitle, text: this.yTitle }, beginAtZero: false },
          ...(hasRightAxis
            ? { y2: { position: 'right' as const, min: 0, max: 1, grid: { drawOnChartArea: false }, title: { display: !!this.y2Title, text: this.y2Title } } }
            : {}),
        },
      },
    };
    this.chart = new Chart(context, configuration);
  }
}
