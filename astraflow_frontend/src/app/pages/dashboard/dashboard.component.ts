import { Component, OnDestroy, OnInit } from '@angular/core';
import { Router } from '@angular/router';
import { Subscription, interval } from 'rxjs';
import { ApiService } from 'src/app/core/services/api.service';

interface DashboardMetric {
  label: string;
  value: string;
  unit?: string;
  comparison: string;
  trend: 'up' | 'down' | 'neutral';
  icon: 'vehicles' | 'speed' | 'alerts' | 'zones';
  accent: 'blue' | 'violet' | 'red' | 'cyan';
  description: string;
}

interface VehicleType {
  label: string;
  count: number;
  percentage: number;
  icon: 'car' | 'bike' | 'bus' | 'truck' | 'other';
  accent: 'blue' | 'amber' | 'violet' | 'red' | 'slate';
}

interface TrafficEvent {
  type: string;
  location: string;
  time: string;
  severity: 'normal' | 'warning' | 'critical';
  icon: 'vehicle' | 'speed' | 'wrong-way' | 'camera' | 'congestion';
}

interface TrafficZone {
  id: string;
  name: string;
  status: 'normal' | 'moderate' | 'congested';
  cameras: number;
  vehicles: number;
  speed?: number;
  x: number;
  y: number;
}

interface CameraDetection {
  label: string;
  confidence: number;
  trackingId: string;
  x: number;
  y: number;
  width: number;
  height: number;
  type: 'car' | 'bus' | 'bike' | 'truck' | 'other';
}

@Component({
  selector: 'app-dashboard',
  templateUrl: './dashboard.component.html',
  styleUrls: ['./dashboard.component.css']
})
export class DashboardComponent implements OnInit, OnDestroy {
  private pollSub?: Subscription;

  currentDate = '';
  ranges: string[] = ['1H', '6H', '24H', '7D'];
  selectedRange = '24H';
  selectedZoneFilter = 'All zones';
  mapZoom = 1;

  dashboardMetrics: DashboardMetric[] = [];
  vehicleTypes: VehicleType[] = [];
  trafficZones: TrafficZone[] = [];
  events: TrafficEvent[] = [];
  detections: CameraDetection[] = [];

  flowPoints = '0,140 455,140';
  speedPoints = '0,150 455,150';
  liveFps = 28;
  liveTrackedCount = 0;

  constructor(
    private apiService: ApiService,
    private router: Router
  ) {}

  ngOnInit(): void {
    this.loadDashboard();
    this.pollSub = interval(5000).subscribe(() => this.loadDashboard());
  }

  ngOnDestroy(): void {
    this.pollSub?.unsubscribe();
  }

  loadDashboard(): void {
    this.apiService.getDashboardData(this.selectedRange).subscribe({
      next: (data) => {
        this.currentDate = data.currentDate || this.currentDate;
        this.dashboardMetrics = data.dashboardMetrics || [];
        this.vehicleTypes = data.vehicleTypes || [];
        this.trafficZones = data.trafficZones || [];
        this.events = data.events || [];
        this.detections = data.detections || [];
        if (data.flowPoints) this.flowPoints = data.flowPoints;
        if (data.speedPoints) this.speedPoints = data.speedPoints;
        this.liveFps = data.liveFps ?? this.liveFps;
        this.liveTrackedCount = data.liveTrackedCount ?? this.detections.length;
      },
      error: () => {}
    });
  }

  get flowAreaPoints(): string {
    return `${this.flowPoints} 455,180 0,180`;
  }

  get statusBreakdown(): { normal: number; moderate: number; congested: number } {
    const total = this.trafficZones.length;
    if (!total) return { normal: 68, moderate: 22, congested: 10 };
    const normal = Math.round((this.trafficZones.filter((z) => z.status === 'normal').length / total) * 100);
    const moderate = Math.round((this.trafficZones.filter((z) => z.status === 'moderate').length / total) * 100);
    const congested = Math.max(0, 100 - normal - moderate);
    return { normal, moderate, congested };
  }

  get statusDonutStyle(): string {
    const b = this.statusBreakdown;
    const stop1 = b.normal;
    const stop2 = b.normal + b.moderate;
    return `conic-gradient(#24d995 0% ${stop1}%, #f6b83f ${stop1}% ${stop2}%, #ff5574 ${stop2}% 100%)`;
  }

  get filteredZoneStatus(): string {
    if (this.selectedZoneFilter === 'All zones') return 'All zones';
    return this.selectedZoneFilter;
  }

  cycleZoneFilter(): void {
    const options = ['All zones', ...this.trafficZones.map((z) => z.id)];
    const idx = options.indexOf(this.selectedZoneFilter);
    this.selectedZoneFilter = options[(idx + 1) % options.length];
  }

  zoomIn(): void {
    this.mapZoom = Math.min(1.4, +(this.mapZoom + 0.1).toFixed(1));
  }

  zoomOut(): void {
    this.mapZoom = Math.max(0.8, +(this.mapZoom - 0.1).toFixed(1));
  }

  resetZoom(): void {
    this.mapZoom = 1;
  }

  openCamera(cameraId: string): void {
    this.router.navigate(['/live-monitor'], { queryParams: { camera: cameraId } });
  }

  navigateTo(path: string): void {
    this.router.navigate([path]);
  }

  getStatusLabel(status: TrafficZone['status']): string {
    switch (status) {
      case 'normal':
        return 'Normal';
      case 'moderate':
        return 'Moderate';
      case 'congested':
        return 'Congested';
      default:
        return 'Unknown';
    }
  }

  setRange(range: string): void {
    this.selectedRange = range;
    this.loadDashboard();
  }

  trackByMetric(index: number, item: DashboardMetric): string {
    return item.label;
  }

  trackByLabel(index: number, item: VehicleType): string {
    return item.label;
  }

  trackByEvent(index: number, item: TrafficEvent): string {
    return item.type + item.time + index;
  }

  trackByDetection(index: number, item: CameraDetection): string {
    return item.trackingId;
  }

  trackByZone(index: number, item: TrafficZone): string {
    return item.id;
  }
}
