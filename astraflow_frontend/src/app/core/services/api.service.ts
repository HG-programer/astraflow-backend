import { Injectable } from '@angular/core';
import { HttpClient, HttpHeaders, HttpParams } from '@angular/common/http';
import { Observable, Subject } from 'rxjs';
import { environment } from 'src/environments/environment';

@Injectable({
  providedIn: 'root'
})
export class ApiService {
  private apiUrl = environment.apiUrl;
  readonly refreshSignal$ = new Subject<void>();

  constructor(private http: HttpClient) {}

  private authHeaders(): HttpHeaders {
    const token = localStorage.getItem('astraflow_token');
    return token ? new HttpHeaders({ Authorization: `Bearer ${token}` }) : new HttpHeaders();
  }

  notifyUpdated(): void {
    this.refreshSignal$.next();
  }

  getDashboardData(range: string = '24H'): Observable<any> {
    return this.http.get(`${this.apiUrl}/dashboard`, { params: new HttpParams().set('range', range) });
  }

  getLiveMonitorData(cameraId: string = 'CAM-01'): Observable<any> {
    return this.http.get(`${this.apiUrl}/live-monitor`, { params: new HttpParams().set('camera_id', cameraId) });
  }

  detectImage(file: File): Observable<any> {
    const formData = new FormData();
    formData.append('imageFile', file, file.name);
    return this.http.post(`${this.apiUrl}/detect/image`, formData);
  }

  detectSampleImage(sample: string): Observable<any> {
    return this.http.post(`${this.apiUrl}/detect/image`, { sample });
  }

  uploadCameraVideo(cameraId: string, file: File): Observable<any> {
    const formData = new FormData();
    formData.append('videoFile', file, file.name);
    return this.http.post(`${this.apiUrl}/cameras/${cameraId}/video`, formData);
  }

  resetCameraVideo(cameraId: string): Observable<any> {
    return this.http.post(`${this.apiUrl}/cameras/${cameraId}/video`, { resetDefault: true });
  }

  getViolationsData(filters?: { severity?: string; status?: string; search?: string }): Observable<any> {
    let params = new HttpParams();
    if (filters?.severity) params = params.set('severity', filters.severity);
    if (filters?.status) params = params.set('status', filters.status);
    if (filters?.search) params = params.set('search', filters.search);
    return this.http.get(`${this.apiUrl}/violations`, { params });
  }

  updateViolationStatus(id: string, status: 'open' | 'reviewed' | 'resolved'): Observable<any> {
    return this.http.patch(`${this.apiUrl}/violations/${id}`, { status });
  }

  getViolationsExportUrl(filters?: { severity?: string; status?: string; search?: string }): string {
    const q = new URLSearchParams();
    if (filters?.severity) q.set('severity', filters.severity);
    if (filters?.status) q.set('status', filters.status);
    if (filters?.search) q.set('search', filters.search);
    const qs = q.toString();
    return `${this.apiUrl}/violations/export${qs ? '?' + qs : ''}`;
  }

  getAnalyticsData(range: string = '24H', zone: string = 'all'): Observable<any> {
    const params = new HttpParams().set('range', range).set('zone', zone);
    return this.http.get(`${this.apiUrl}/analytics`, { params });
  }

  getAnalyticsExportUrl(range: string = '24H', zone: string = 'all'): string {
    return `${this.apiUrl}/analytics/export?range=${encodeURIComponent(range)}&zone=${encodeURIComponent(zone)}`;
  }

  getCameras(): Observable<any> {
    return this.http.get(`${this.apiUrl}/cameras`);
  }

  createCamera(payload: any): Observable<any> {
    return this.http.post(`${this.apiUrl}/cameras`, payload);
  }

  updateCamera(id: string, payload: any): Observable<any> {
    return this.http.patch(`${this.apiUrl}/cameras/${id}`, payload);
  }

  deleteCamera(id: string): Observable<any> {
    return this.http.delete(`${this.apiUrl}/cameras/${id}`);
  }

  refreshCameras(): Observable<any> {
    return this.http.post(`${this.apiUrl}/cameras/refresh`, {});
  }

  getReports(type?: string): Observable<any> {
    let params = new HttpParams();
    if (type && type !== 'All reports') params = params.set('type', type);
    return this.http.get(`${this.apiUrl}/reports`, { params });
  }

  generateReport(payload: { type: string; period: string; format?: string }): Observable<any> {
    return this.http.post(`${this.apiUrl}/reports/generate`, payload);
  }

  getReportDownloadUrl(id: number): string {
    return `${this.apiUrl}/reports/${id}/download`;
  }

  getSettings(): Observable<any> {
    return this.http.get(`${this.apiUrl}/settings`);
  }

  updateSettings(payload: any): Observable<any> {
    return this.http.put(`${this.apiUrl}/settings`, payload);
  }

  resetSettings(): Observable<any> {
    return this.http.post(`${this.apiUrl}/settings/reset`, {});
  }

  getNotifications(): Observable<any> {
    return this.http.get(`${this.apiUrl}/notifications`);
  }

  markNotificationRead(id: number): Observable<any> {
    return this.http.patch(`${this.apiUrl}/notifications/${id}/read`, {});
  }

  markAllNotificationsRead(): Observable<any> {
    return this.http.post(`${this.apiUrl}/notifications/read-all`, {});
  }

  changePassword(currentPassword: string, newPassword: string): Observable<any> {
    return this.http.post(
      `${this.apiUrl}/auth/change-password`,
      { currentPassword, newPassword },
      { headers: this.authHeaders() }
    );
  }

  logoutAllSessions(): Observable<any> {
    return this.http.post(
      `${this.apiUrl}/auth/logout-all`,
      {},
      { headers: this.authHeaders() }
    );
  }
}
