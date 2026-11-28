import { Component, OnDestroy, OnInit } from '@angular/core';
import { Subscription, interval } from 'rxjs';
import { ApiService } from '../../core/services/api.service';

@Component({
  selector: 'app-notifications',
  templateUrl: './notifications.component.html',
  styleUrls: ['./notifications.component.css']
})
export class NotificationsComponent implements OnInit, OnDestroy {
  isOpen = false;
  notifications: any[] = [];
  private subs = new Subscription();

  constructor(private apiService: ApiService) {}

  ngOnInit(): void {
    this.loadNotifications();
    this.subs.add(interval(8000).subscribe(() => this.loadNotifications()));
    this.subs.add(this.apiService.refreshSignal$.subscribe(() => this.loadNotifications()));
  }

  ngOnDestroy(): void {
    this.subs.unsubscribe();
  }

  loadNotifications(): void {
    this.apiService.getNotifications().subscribe({
      next: (res) => {
        this.notifications = res?.notifications || [];
      },
      error: () => {}
    });
  }

  get unreadCount(): number {
    return this.notifications.filter((n) => n.unread).length;
  }

  toggle(): void {
    this.isOpen = !this.isOpen;
    if (this.isOpen) {
      this.loadNotifications();
    }
  }

  close(): void {
    this.isOpen = false;
  }

  markAsRead(id: number): void {
    const notification = this.notifications.find((item) => item.id === id);
    if (notification && notification.unread) {
      notification.unread = false;
      this.apiService.markNotificationRead(id).subscribe({ error: () => {} });
    }
  }

  markAllAsRead(): void {
    this.notifications.forEach((n) => (n.unread = false));
    this.apiService.markAllNotificationsRead().subscribe({ error: () => {} });
  }
}
