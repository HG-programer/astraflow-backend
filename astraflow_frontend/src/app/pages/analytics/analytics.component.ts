import { Component, OnInit } from '@angular/core';
import { Router } from '@angular/router';
import { ApiService } from 'src/app/core/services/api.service';

interface KpiMetric {
  label: string;
  value: string;
  unit?: string;
  change: string;
  trend: 'up' | 'down';
  icon: 'vehicles' | 'speed' | 'duration' | 'alerts';
  accent: 'blue' | 'violet' | 'cyan' | 'red';
}

interface VehicleDistribution {
  label: string;
  count: number;
  percentage: number;
  accent: string;
}

interface ZonePerformance {
  id: string;
  name: string;
  vehicles: number;
  speed: number;
  status: 'normal' | 'moderate' | 'congested';
  statusLabel: string;
}

const ACCENT_COLORS: Record<string, string> = {
  blue: '#2b8cff',
  amber: '#f6b83f',
  violet: '#8a70ff',
  red: '#ff5574',
  slate: '#6d849e'
};

@Component({
  selector: 'app-analytics',
  templateUrl: './analytics.component.html',
  styleUrls: ['./analytics.component.css']
})
export class AnalyticsComponent implements OnInit {
  currentDate = '';
  ranges: string[] = ['1H', '6H', '24H', '7D'];
  selectedRange = '24H';
  selectedZone = 'all';

  kpiMetrics: KpiMetric[] = [];
  vehicleDistribution: VehicleDistribution[] = [];
  zones: ZonePerformance[] = [];
  allZoneIds: string[] = [];

  volumePoints = '0,200 760,200';
  previousVolumePoints = '0,220 760,220';
  speedPoints = '0,120 650,120';
  peakTraffic = { time: '4 PM', vehicles: 842, fillPercent: 84 };
  networkEfficiency = 91;
  totalTracked = 248;

  constructor(
    private apiService: ApiService,
    private router: Router
  ) {}

  ngOnInit(): void {
    this.loadAnalytics();
  }

  loadAnalytics(): void {
    this.apiService.getAnalyticsData(this.selectedRange, this.selectedZone).subscribe({
      next: (res) => {
        this.currentDate = res.currentDate || this.currentDate;
        this.kpiMetrics = res.kpiMetrics || [];
        this.vehicleDistribution = res.vehicleDistribution || [];
        this.zones = res.zones || [];
        if (this.selectedZone === 'all' && this.zones.length > 0) {
          this.allZoneIds = this.zones.map((z) => z.id);
        }
        if (res.volumePoints) this.volumePoints = res.volumePoints;
        if (res.previousVolumePoints) this.previousVolumePoints = res.previousVolumePoints;
        if (res.speedPoints) this.speedPoints = res.speedPoints;
        if (res.peakTraffic) this.peakTraffic = res.peakTraffic;
        if (res.networkEfficiency !== undefined) this.networkEfficiency = res.networkEfficiency;
        if (res.totalTracked !== undefined) this.totalTracked = res.totalTracked;
      },
      error: () => {}
    });
  }

  get volumeAreaPoints(): string {
    return `${this.volumePoints} 760,260 0,260`;
  }

  get averageSpeedValue(): string {
    const m = this.kpiMetrics.find((item) => item.icon === 'speed');
    return m ? m.value : '42';
  }

  get donutBackground(): string {
    if (!this.vehicleDistribution.length) {
      return 'conic-gradient(#2b8cff 0% 50%, #f6b83f 50% 67%, #8a70ff 67% 74%, #ff5574 74% 77%, #6d849e 77% 100%)';
    }
    let acc = 0;
    const stops = this.vehicleDistribution.map((v) => {
      const start = acc;
      acc = Math.min(100, acc + v.percentage);
      const color = ACCENT_COLORS[v.accent] || '#6d849e';
      return `${color} ${start}% ${acc}%`;
    });
    return `conic-gradient(${stops.join(', ')})`;
  }

  setRange(range: string): void {
    this.selectedRange = range;
    this.loadAnalytics();
  }

  cycleZone(): void {
    const options = ['all', ...this.allZoneIds];
    const idx = options.indexOf(this.selectedZone);
    this.selectedZone = options[(idx + 1) % options.length];
    this.loadAnalytics();
  }

  exportAnalytics(): void {
    window.open(this.apiService.getAnalyticsExportUrl(this.selectedRange, this.selectedZone), '_blank');
  }

  viewCameras(): void {
    this.router.navigate(['/cameras']);
  }
}
