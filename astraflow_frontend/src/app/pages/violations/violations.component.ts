import { Component, OnDestroy, OnInit } from '@angular/core';
import { Subscription, interval } from 'rxjs';
import { ApiService } from 'src/app/core/services/api.service';

type ViolationSeverity = 'critical' | 'warning' | 'normal';
type ViolationStatus = 'open' | 'reviewed' | 'resolved';

interface Violation {
  id: string;
  type: string;
  description: string;
  location: string;
  camera: string;
  vehicle: string;
  vehicleType: 'Car' | 'Bike' | 'Bus' | 'Truck' | string;
  time: string;
  date: string;
  severity: ViolationSeverity;
  status: ViolationStatus;
  confidence: number;
}

@Component({
  selector: 'app-violations',
  templateUrl: './violations.component.html',
  styleUrls: ['./violations.component.css']
})
export class ViolationsComponent implements OnInit, OnDestroy {
  private pollSub?: Subscription;

  searchTerm = '';
  selectedSeverity = 'all';
  selectedStatus = 'all';

  violations: Violation[] = [];
  selectedViolation: Violation | null = null;
  toastMessage = '';

  constructor(private apiService: ApiService) {}

  ngOnInit(): void {
    this.loadViolations();
    this.pollSub = interval(8000).subscribe(() => this.loadViolations());
  }

  ngOnDestroy(): void {
    this.pollSub?.unsubscribe();
  }

  loadViolations(): void {
    this.apiService.getViolationsData().subscribe({
      next: (res) => {
        this.violations = res?.violations || [];
      },
      error: () => {}
    });
  }

  get filteredViolations(): Violation[] {
    const search = this.searchTerm.trim().toLowerCase();

    return this.violations.filter((violation) => {
      const matchesSearch =
        !search ||
        violation.id.toLowerCase().includes(search) ||
        violation.type.toLowerCase().includes(search) ||
        violation.location.toLowerCase().includes(search) ||
        violation.camera.toLowerCase().includes(search) ||
        violation.vehicle.toLowerCase().includes(search);

      const matchesSeverity =
        this.selectedSeverity === 'all' ||
        violation.severity === this.selectedSeverity;

      const matchesStatus =
        this.selectedStatus === 'all' ||
        violation.status === this.selectedStatus;

      return matchesSearch && matchesSeverity && matchesStatus;
    });
  }

  get totalViolations(): number {
    return this.violations.length;
  }

  get criticalCount(): number {
    return this.violations.filter((v) => v.severity === 'critical').length;
  }

  get warningCount(): number {
    return this.violations.filter((v) => v.severity === 'warning').length;
  }

  get openCount(): number {
    return this.violations.filter((v) => v.status === 'open').length;
  }

  clearFilters(): void {
    this.searchTerm = '';
    this.selectedSeverity = 'all';
    this.selectedStatus = 'all';
  }

  reviewViolation(violation: Violation): void {
    this.selectedViolation = { ...violation };
  }

  closeReview(): void {
    this.selectedViolation = null;
  }

  setViolationStatus(status: ViolationStatus): void {
    if (!this.selectedViolation) return;
    const id = this.selectedViolation.id;
    this.apiService.updateViolationStatus(id, status).subscribe({
      next: (res) => {
        const updated = res?.violation;
        if (updated) {
          this.violations = this.violations.map((v) => (v.id === id ? updated : v));
        }
        this.selectedViolation = null;
        this.apiService.notifyUpdated();
        this.showToast(`Updated ${id} to ${status}`);
      },
      error: () => this.showToast('Failed to update violation status')
    });
  }

  exportReport(): void {
    const url = this.apiService.getViolationsExportUrl({
      severity: this.selectedSeverity,
      status: this.selectedStatus,
      search: this.searchTerm
    });
    window.open(url, '_blank');
  }

  private showToast(msg: string): void {
    this.toastMessage = msg;
    setTimeout(() => (this.toastMessage = ''), 3000);
  }

  trackByViolation(index: number, violation: Violation): string {
    return violation.id;
  }
}
