import { AfterViewInit, Component, ElementRef, Input, OnChanges, OnDestroy, ViewChild } from '@angular/core';
import { NgIf, NgStyle } from '@angular/common';
import { Chart, ChartConfiguration } from 'chart.js';
import { ChartSeries, fullLabel, LabelFormat, shortLabel } from './chart-types';
import { registerCharts } from './chart-setup';

/** Barres (Chart.js), verticales ou horizontales, simples ou empilées. Même cycle de vie que LineChartComponent. */
@Component({
  selector: 'app-bar-chart',
  imports: [NgStyle, NgIf],
  template: `
    <div class="box" [ngStyle]="{ height: height + 'px' }">
      <canvas #canvas role="img" [attr.aria-label]="ariaLabel"></canvas>
      <div class="empty muted" *ngIf="labels.length === 0">Aucune donnée.</div>
    </div>
  `,
  styles: [`
    .box { position: relative; width: 100%; }
    .empty { position: absolute; inset: 0; display: flex; align-items: center; justify-content: center; background: rgba(255,255,255,0.85); }
  `],
})
export class BarChartComponent implements AfterViewInit, OnChanges, OnDestroy {
  @ViewChild('canvas') canvas!: ElementRef<HTMLCanvasElement>;
  @Input() labels: string[] = [];
  @Input() series: ChartSeries[] = [];
  @Input() labelFormat: LabelFormat = 'raw';
  @Input() horizontal = false;
  @Input() stacked = false;
  @Input() height = 260;
  @Input() ariaLabel = 'Graphique en barres';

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
    const configuration: ChartConfiguration<'bar'> = {
      type: 'bar',
      data: {
        labels: this.labels,
        datasets: this.series.map((s) => ({
          label: s.label,
          data: s.data,
          backgroundColor: s.colors ?? s.color,
          borderRadius: 3,
          maxBarThickness: 36,
        })),
      },
      options: {
        indexAxis: this.horizontal ? 'y' : 'x',
        responsive: true,
        maintainAspectRatio: false,
        animation: false,
        plugins: {
          legend: { display: this.series.length > 1, position: 'bottom', labels: { boxWidth: 14 } },
          tooltip: { callbacks: { title: (items) => fullLabel(items[0]?.label ?? '') } },
        },
        scales: {
          x: {
            stacked: this.stacked,
            grid: { display: this.horizontal },
            ticks: this.horizontal
              ? {}
              : { maxRotation: 0, autoSkip: true, maxTicksLimit: 12, callback: (value) => shortLabel(this.labels[Number(value)] ?? '', this.labelFormat) },
          },
          y: { stacked: this.stacked, beginAtZero: true, ticks: { precision: 0 } },
        },
      },
    };
    this.chart = new Chart(context, configuration);
  }
}
