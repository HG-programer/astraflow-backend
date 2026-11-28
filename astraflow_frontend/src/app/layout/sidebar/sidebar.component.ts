import { Component, OnDestroy, OnInit } from '@angular/core';
import { Router } from '@angular/router';
import { Subscription, interval } from 'rxjs';
import { ApiService } from '../../core/services/api.service';

@Component({
  selector: 'app-sidebar',
  templateUrl: './sidebar.component.html',
  styleUrls: ['./sidebar.component.css']
})
export class SidebarComponent implements OnInit, OnDestroy {
  openViolationsCount = 0;
  private subs = new Subscription();

  constructor(
    public router: Router,
    private apiService: ApiService
  ) {}

  ngOnInit(): void {
    this.loadCounts();
    this.subs.add(interval(8000).subscribe(() => this.loadCounts()));
    this.subs.add(this.apiService.refreshSignal$.subscribe(() => this.loadCounts()));
  }

  ngOnDestroy(): void {
    this.subs.unsubscribe();
  }

  private loadCounts(): void {
    this.apiService.getViolationsData({ status: 'open' }).subscribe({
      next: (res) => {
        this.openViolationsCount = (res?.violations || []).length;
      },
      error: () => {}
    });
  }

  navigateTo(route: string): void {
    this.router.navigate([route]);
  }
}
