import { Component, OnInit } from '@angular/core';
import { Router } from '@angular/router';
import { ApiService } from 'src/app/core/services/api.service';

interface Camera {
  id: string;
  name: string;
  location: string;
  status: 'online' | 'warning' | 'offline';
  stream: 'live' | 'standby' | 'offline';
  vehicles: number;
  fps: number;
  resolution: string;
  lastSeen: string;
  zone: string;
  health: number;
  flowDirection?: string;
}

@Component({
  selector: 'app-cameras',
  templateUrl: './cameras.component.html',
  styleUrls: ['./cameras.component.css']
})
export class CamerasComponent implements OnInit {
  searchTerm = '';
  selectedStatus = 'all';
  cameras: Camera[] = [];
  toastMessage = '';

  showAddModal = false;
  newCamera = {
    name: '',
    location: '',
    zone: 'Zone G',
    resolution: '1080p',
    status: 'online',
    flowDirection: 'down'
  };

  editingCamera: Camera | null = null;

  constructor(
    private apiService: ApiService,
    private router: Router
  ) {}

  ngOnInit(): void {
    this.loadCameras();
  }

  loadCameras(): void {
    this.apiService.getCameras().subscribe({
      next: (res) => {
        this.cameras = res?.cameras || [];
      },
      error: () => {}
    });
  }

  get filteredCameras(): Camera[] {
    return this.cameras.filter((camera) => {
      const matchesSearch =
        !this.searchTerm ||
        camera.id.toLowerCase().includes(this.searchTerm.toLowerCase()) ||
        camera.name.toLowerCase().includes(this.searchTerm.toLowerCase()) ||
        camera.location.toLowerCase().includes(this.searchTerm.toLowerCase());

      const matchesStatus =
        this.selectedStatus === 'all' ||
        camera.status === this.selectedStatus;

      return matchesSearch && matchesStatus;
    });
  }

  get onlineCount(): number {
    return this.cameras.filter((c) => c.status === 'online').length;
  }

  get warningCount(): number {
    return this.cameras.filter((c) => c.status === 'warning').length;
  }

  get offlineCount(): number {
    return this.cameras.filter((c) => c.status === 'offline').length;
  }

  get totalVehicles(): number {
    return this.cameras.reduce((total, c) => total + c.vehicles, 0);
  }

  setStatus(status: string): void {
    this.selectedStatus = status;
  }

  clearSearch(): void {
    this.searchTerm = '';
  }

  refreshCameras(): void {
    this.apiService.refreshCameras().subscribe({
      next: (res) => {
        this.cameras = res?.cameras || this.cameras;
        this.showToast('Camera network refreshed');
      },
      error: () => this.showToast('Failed to refresh camera network')
    });
  }

  openAddModal(): void {
    this.newCamera = {
      name: '',
      location: '',
      zone: 'Zone G',
      resolution: '1080p',
      status: 'online',
      flowDirection: 'down'
    };
    this.showAddModal = true;
  }

  submitNewCamera(): void {
    if (!this.newCamera.name.trim()) return;
    this.apiService.createCamera(this.newCamera).subscribe({
      next: (res) => {
        if (res?.camera) {
          this.cameras = [...this.cameras, res.camera];
        }
        this.showAddModal = false;
        this.apiService.notifyUpdated();
        this.showToast(`Added ${res?.camera?.id || 'camera'}`);
      },
      error: (err) => this.showToast(err?.error?.error || 'Failed to add camera')
    });
  }

  openCamera(camera: Camera): void {
    this.router.navigate(['/live-monitor'], { queryParams: { camera: camera.id } });
  }

  manageCamera(camera: Camera): void {
    this.editingCamera = { ...camera };
  }

  saveCameraEdit(): void {
    if (!this.editingCamera) return;
    const cam = this.editingCamera;
    this.apiService.updateCamera(cam.id, {
      name: cam.name,
      location: cam.location,
      zone: cam.zone,
      status: cam.status,
      resolution: cam.resolution,
      flowDirection: cam.flowDirection || 'down'
    }).subscribe({
      next: (res) => {
        if (res?.camera) {
          this.cameras = this.cameras.map((c) => (c.id === cam.id ? res.camera : c));
        }
        this.editingCamera = null;
        this.apiService.notifyUpdated();
        this.showToast(`Updated ${cam.id}`);
      },
      error: () => this.showToast('Failed to update camera')
    });
  }

  deleteManagedCamera(): void {
    if (!this.editingCamera) return;
    const id = this.editingCamera.id;
    this.apiService.deleteCamera(id).subscribe({
      next: () => {
        this.cameras = this.cameras.filter((c) => c.id !== id);
        this.editingCamera = null;
        this.apiService.notifyUpdated();
        this.showToast(`Removed ${id}`);
      },
      error: () => this.showToast('Failed to remove camera')
    });
  }

  private showToast(msg: string): void {
    this.toastMessage = msg;
    setTimeout(() => (this.toastMessage = ''), 3000);
  }

  trackByCamera(index: number, camera: Camera): string {
    return camera.id;
  }
}
