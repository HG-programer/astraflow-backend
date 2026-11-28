import { Component, ElementRef, OnDestroy, OnInit, ViewChild } from '@angular/core';
import { ActivatedRoute, Router } from '@angular/router';
import { Subscription, interval } from 'rxjs';
import { ApiService } from 'src/app/core/services/api.service';
import { environment } from 'src/environments/environment';

interface Camera {
  id: string;
  name: string;
  location: string;
  status: 'online' | 'warning' | 'offline';
  vehicles: number;
  fps: number;
  congestion: 'normal' | 'moderate' | 'congested';
}

interface Detection {
  id: string;
  type: 'car' | 'bus' | 'bike' | 'truck';
  confidence: number;
  speed: number;
  lane: string;
  status: 'normal' | 'warning' | 'critical';
}

interface Activity {
  type: string;
  camera: string;
  time: string;
  severity: 'normal' | 'warning' | 'critical';
}

@Component({
  selector: 'app-live-monitor',
  templateUrl: './live-monitor.component.html',
  styleUrls: ['./live-monitor.component.css']
})
export class LiveMonitorComponent implements OnInit, OnDestroy {
  @ViewChild('feedContainer') feedContainer?: ElementRef<HTMLDivElement>;

  private pollSub?: Subscription;
  private streamNonce = Date.now();

  selectedCameraId = 'CAM-01';
  cameras: Camera[] = [];
  detections: Detection[] = [];
  activities: Activity[] = [];

  insights = {
    vehicles: 0,
    avgSpeed: 42,
    tracked: 0,
    fps: 28,
    congestionLoad: 32,
    streamStatus: 'Stable',
    inferenceStatus: 'Active'
  };

  // Interactive image/video AI analysis state
  analyzedImageUrl: string | null = null;
  analyzedSummary = '';
  isAnalyzing = false;
  toastMessage = '';

  constructor(
    private apiService: ApiService,
    private route: ActivatedRoute,
    private router: Router
  ) {}

  ngOnInit(): void {
    const camParam = this.route.snapshot.queryParamMap.get('camera');
    if (camParam) {
      this.selectedCameraId = camParam;
    }
    this.fetchData();
    this.pollSub = interval(3000).subscribe(() => this.fetchData());
  }

  ngOnDestroy(): void {
    this.pollSub?.unsubscribe();
  }

  get videoStreamUrl(): string {
    return `${environment.apiUrl}/video_feed?camera_id=${encodeURIComponent(this.selectedCameraId)}&t=${this.streamNonce}`;
  }

  fetchData(): void {
    this.apiService.getLiveMonitorData(this.selectedCameraId).subscribe({
      next: (data) => {
        this.cameras = data.cameras || [];
        if (!this.analyzedImageUrl) {
          this.detections = data.detections || [];
        }
        this.activities = data.activities || [];
        if (data.insights) {
          this.insights = data.insights;
        }
      },
      error: () => {}
    });
  }

  get selectedCamera(): Camera {
    return (
      this.cameras.find((camera) => camera.id === this.selectedCameraId) ||
      this.cameras[0] || {
        id: this.selectedCameraId,
        name: 'Central Junction',
        location: 'Sector 12 · Main Road',
        status: 'online',
        vehicles: 0,
        fps: 28,
        congestion: 'normal'
      }
    );
  }

  selectCamera(cameraId: string): void {
    this.selectedCameraId = cameraId;
    this.analyzedImageUrl = null;
    this.analyzedSummary = '';
    this.streamNonce = Date.now();
    this.fetchData();
  }

  onImageSelected(event: Event): void {
    const input = event.target as HTMLInputElement;
    const file = input.files?.[0];
    if (!file) return;

    this.isAnalyzing = true;
    this.apiService.detectImage(file).subscribe({
      next: (res) => {
        this.isAnalyzing = false;
        const d = res?.data;
        if (d) {
          this.analyzedImageUrl = d.annotated_image_base64;
          this.analyzedSummary = `${file.name}: ${d.total_vehicles} object(s) detected`;
          this.detections = (d.detections || []).map((item: any) => ({
            id: item.trackingId || item.id,
            type: ['car', 'bus', 'bike', 'truck'].includes(item.type) ? item.type : 'car',
            confidence: Math.round(item.confidence),
            speed: 0,
            lane: 'Static Frame',
            status: 'normal'
          }));
          this.apiService.notifyUpdated();
          this.showToast(this.analyzedSummary);
        }
        input.value = '';
      },
      error: (err) => {
        this.isAnalyzing = false;
        this.showToast(err?.error?.error || 'Image analysis failed');
        input.value = '';
      }
    });
  }

  onVideoSelected(event: Event): void {
    const input = event.target as HTMLInputElement;
    const file = input.files?.[0];
    if (!file) return;

    this.isAnalyzing = true;
    this.apiService.uploadCameraVideo(this.selectedCameraId, file).subscribe({
      next: () => {
        this.isAnalyzing = false;
        this.analyzedImageUrl = null;
        this.analyzedSummary = '';
        this.streamNonce = Date.now();
        this.apiService.notifyUpdated();
        this.showToast(`Streaming ${file.name} on ${this.selectedCameraId}`);
        input.value = '';
      },
      error: (err) => {
        this.isAnalyzing = false;
        this.showToast(err?.error?.error || 'Video upload failed');
        input.value = '';
      }
    });
  }

  backToLiveStream(): void {
    this.analyzedImageUrl = null;
    this.analyzedSummary = '';
    this.streamNonce = Date.now();
    this.fetchData();
  }

  resetDefaultFeed(): void {
    this.apiService.resetCameraVideo(this.selectedCameraId).subscribe({
      next: () => {
        this.backToLiveStream();
        this.showToast(`Reset ${this.selectedCameraId} to default sample feed`);
      },
      error: () => {}
    });
  }

  toggleFullscreen(): void {
    const el = this.feedContainer?.nativeElement;
    if (!el) return;
    if (!document.fullscreenElement) {
      el.requestFullscreen?.().catch(() => {});
    } else {
      document.exitFullscreen?.().catch(() => {});
    }
  }

  goToViolations(): void {
    this.router.navigate(['/violations']);
  }

  private showToast(msg: string): void {
    this.toastMessage = msg;
    setTimeout(() => {
      this.toastMessage = '';
    }, 3500);
  }

  getStatusLabel(status: Camera['status']): string {
    switch (status) {
      case 'online':
        return 'Online';
      case 'warning':
        return 'Attention';
      case 'offline':
        return 'Offline';
      default:
        return 'Unknown';
    }
  }

  getCongestionLabel(congestion: Camera['congestion']): string {
    switch (congestion) {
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

  getDetectionLabel(type: Detection['type']): string {
    return type.charAt(0).toUpperCase() + type.slice(1);
  }

  trackByCamera(index: number, camera: Camera): string {
    return camera.id;
  }

  trackByDetection(index: number, detection: Detection): string {
    return detection.id;
  }

  trackByActivity(index: number, activity: Activity): string {
    return activity.type + activity.time + index;
  }
}
