import { Component, OnInit } from '@angular/core';
import { ApiService } from 'src/app/core/services/api.service';

interface SettingSection {
  id: string;
  label: string;
  description: string;
}

@Component({
  selector: 'app-settings',
  templateUrl: './settings.component.html',
  styleUrls: ['./settings.component.css']
})
export class SettingsComponent implements OnInit {
  activeSection = 'general';

  sections: SettingSection[] = [
    { id: 'general', label: 'General', description: 'Workspace and application preferences' },
    { id: 'notifications', label: 'Notifications', description: 'Alerts and system notifications' },
    { id: 'monitoring', label: 'Monitoring', description: 'Traffic detection preferences' },
    { id: 'security', label: 'Security', description: 'Account and access controls' }
  ];

  workspaceName = 'AstraFlow Traffic Intelligence';
  defaultRange = '24H';
  emailNotifications = true;
  criticalAlerts = true;
  cameraOfflineAlerts = true;
  soundAlerts = false;
  autoRefresh = true;
  refreshInterval = '30';
  detectionSensitivity = 'balanced';
  vehicleDetection = true;
  speedMonitoring = true;
  speedLimitKmh = 50;
  darkMode = true;

  showPasswordModal = false;
  currentPassword = '';
  newPassword = '';
  toastMessage = '';
  toastType: 'success' | 'error' = 'success';

  constructor(private apiService: ApiService) {}

  ngOnInit(): void {
    this.apiService.getSettings().subscribe({
      next: (res) => {
        if (res?.settings) {
          this.applySettings(res.settings);
        }
      },
      error: () => {}
    });
  }

  private applySettings(s: any): void {
    this.workspaceName = s.workspaceName ?? this.workspaceName;
    this.defaultRange = s.defaultRange ?? this.defaultRange;
    this.emailNotifications = s.emailNotifications ?? this.emailNotifications;
    this.criticalAlerts = s.criticalAlerts ?? this.criticalAlerts;
    this.cameraOfflineAlerts = s.cameraOfflineAlerts ?? this.cameraOfflineAlerts;
    this.soundAlerts = s.soundAlerts ?? this.soundAlerts;
    this.autoRefresh = s.autoRefresh ?? this.autoRefresh;
    this.refreshInterval = String(s.refreshInterval ?? this.refreshInterval);
    this.detectionSensitivity = s.detectionSensitivity ?? this.detectionSensitivity;
    this.vehicleDetection = s.vehicleDetection ?? this.vehicleDetection;
    this.speedMonitoring = s.speedMonitoring ?? this.speedMonitoring;
    this.speedLimitKmh = Number(s.speedLimitKmh ?? this.speedLimitKmh);
    this.darkMode = s.darkMode ?? this.darkMode;
  }

  setSection(sectionId: string): void {
    this.activeSection = sectionId;
  }

  saveChanges(): void {
    this.apiService.updateSettings({
      workspaceName: this.workspaceName,
      defaultRange: this.defaultRange,
      emailNotifications: this.emailNotifications,
      criticalAlerts: this.criticalAlerts,
      cameraOfflineAlerts: this.cameraOfflineAlerts,
      soundAlerts: this.soundAlerts,
      autoRefresh: this.autoRefresh,
      refreshInterval: this.refreshInterval,
      detectionSensitivity: this.detectionSensitivity,
      vehicleDetection: this.vehicleDetection,
      speedMonitoring: this.speedMonitoring,
      speedLimitKmh: Number(this.speedLimitKmh),
      darkMode: this.darkMode
    }).subscribe({
      next: (res) => {
        if (res?.settings) this.applySettings(res.settings);
        this.showToast('Settings saved to backend', 'success');
      },
      error: () => this.showToast('Failed to save settings', 'error')
    });
  }

  resetChanges(): void {
    this.apiService.resetSettings().subscribe({
      next: (res) => {
        if (res?.settings) this.applySettings(res.settings);
        this.showToast('Settings reset to defaults', 'success');
      },
      error: () => this.showToast('Failed to reset settings', 'error')
    });
  }

  submitPasswordChange(): void {
    if (!this.currentPassword || this.newPassword.length < 8) {
      this.showToast('Enter current password and an 8+ char new password', 'error');
      return;
    }
    this.apiService.changePassword(this.currentPassword, this.newPassword).subscribe({
      next: () => {
        this.showPasswordModal = false;
        this.currentPassword = '';
        this.newPassword = '';
        this.showToast('Password updated', 'success');
      },
      error: (err) => this.showToast(err?.error?.error || 'Could not update password', 'error')
    });
  }

  signOutOtherSessions(): void {
    this.apiService.logoutAllSessions().subscribe({
      next: (res) => {
        this.showToast(`Signed out ${res?.revokedOtherSessions ?? 0} other session(s)`, 'success');
      },
      error: () => this.showToast('Failed to sign out other sessions', 'error')
    });
  }

  private showToast(msg: string, type: 'success' | 'error'): void {
    this.toastMessage = msg;
    this.toastType = type;
    setTimeout(() => (this.toastMessage = ''), 3200);
  }
}
