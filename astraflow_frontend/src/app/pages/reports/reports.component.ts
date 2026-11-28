import { Component, OnInit } from '@angular/core';
import { ApiService } from 'src/app/core/services/api.service';

interface Report {
  id: number;
  name: string;
  type: string;
  period: string;
  generated: string;
  status: 'Ready' | 'Processing';
  format: 'PDF' | 'CSV' | 'JSON';
  size: string;
  summary?: any;
}

@Component({
  selector: 'app-reports',
  templateUrl: './reports.component.html',
  styleUrls: ['./reports.component.css']
})
export class ReportsComponent implements OnInit {
  selectedPeriod = 'Last 7 days';
  selectedType = 'All reports';
  selectedFormat: 'CSV' | 'JSON' = 'CSV';

  reports: Report[] = [];
  viewingReport: Report | null = null;
  toastMessage = '';

  reportTypes = [
    'Traffic Summary',
    'Violations',
    'Vehicle Analytics',
    'Camera Health'
  ];

  constructor(private apiService: ApiService) {}

  ngOnInit(): void {
    this.loadReports();
  }

  loadReports(): void {
    this.apiService.getReports().subscribe({
      next: (res) => {
        this.reports = res?.reports || [];
      },
      error: () => {}
    });
  }

  get filteredReports(): Report[] {
    if (this.selectedType === 'All reports') return this.reports;
    return this.reports.filter((r) => r.type === this.selectedType);
  }

  get totalReportsCount(): number {
    return this.reports.length;
  }

  get trafficReportsCount(): number {
    return this.reports.filter((r) => r.type === 'Traffic Summary' || r.type === 'Vehicle Analytics').length;
  }

  get violationReportsCount(): number {
    return this.reports.filter((r) => r.type === 'Violations').length;
  }

  get exportsCount(): number {
    return this.reports.filter((r) => r.status === 'Ready').length;
  }

  generateReport(): void {
    this.apiService
      .generateReport({
        type: this.selectedType,
        period: this.selectedPeriod,
        format: this.selectedFormat
      })
      .subscribe({
        next: (res) => {
          if (res?.report) {
            this.reports = [res.report, ...this.reports];
            this.apiService.notifyUpdated();
            this.showToast(`Generated ${res.report.name}`);
          }
        },
        error: () => this.showToast('Failed to generate report')
      });
  }

  downloadReport(report: Report): void {
    window.open(this.apiService.getReportDownloadUrl(report.id), '_blank');
  }

  viewReport(report: Report): void {
    this.viewingReport = report;
  }

  closeReportModal(): void {
    this.viewingReport = null;
  }

  setPeriod(period: string): void {
    this.selectedPeriod = period;
  }

  cycleTypeFilter(): void {
    const opts = ['All reports', ...this.reportTypes];
    const idx = opts.indexOf(this.selectedType);
    this.selectedType = opts[(idx + 1) % opts.length];
  }

  private showToast(msg: string): void {
    this.toastMessage = msg;
    setTimeout(() => (this.toastMessage = ''), 3000);
  }
}
