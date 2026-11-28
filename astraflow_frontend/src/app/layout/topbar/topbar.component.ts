import {
  Component,
  ElementRef,
  EventEmitter,
  HostListener,
  OnInit,
  Output,
  ViewChild
} from '@angular/core';
import { Router } from '@angular/router';
import { AuthService, AuthUser } from '../../core/services/auth.service';
import { ApiService } from '../../core/services/api.service';

interface SearchResult {
  label: string;
  subtitle: string;
  route: string;
  queryParams?: Record<string, string>;
}

@Component({
  selector: 'app-topbar',
  templateUrl: './topbar.component.html',
  styleUrls: ['./topbar.component.css']
})
export class TopbarComponent implements OnInit {
  @Output() menuClick = new EventEmitter<void>();
  @ViewChild('searchInput') searchInput?: ElementRef<HTMLInputElement>;

  user: AuthUser | null = null;
  searchQuery = '';
  searchFocused = false;
  cameras: any[] = [];

  private readonly staticPages: SearchResult[] = [
    { label: 'Dashboard Overview', subtitle: 'Page · Network KPIs & traffic flow', route: '/dashboard' },
    { label: 'Live Monitor', subtitle: 'Page · Real-time video stream & AI inference', route: '/live-monitor' },
    { label: 'Violations Log', subtitle: 'Page · Speed & wrong-way events', route: '/violations' },
    { label: 'Traffic Analytics', subtitle: 'Page · Volume, speed & zone performance', route: '/analytics' },
    { label: 'Camera Network', subtitle: 'Page · Manage camera connections', route: '/cameras' },
    { label: 'Reports & Exports', subtitle: 'Page · Generate & download CSV/JSON reports', route: '/reports' },
    { label: 'System Settings', subtitle: 'Page · Sensitivity, speed limit & security', route: '/settings' }
  ];

  constructor(
    private authService: AuthService,
    private apiService: ApiService,
    private router: Router
  ) {}

  ngOnInit(): void {
    this.authService.currentUser$.subscribe((u) => {
      this.user = u;
    });
    this.apiService.getCameras().subscribe({
      next: (res) => {
        this.cameras = res?.cameras || [];
      },
      error: () => {}
    });
  }

  @HostListener('window:keydown', ['$event'])
  handleShortcut(event: KeyboardEvent): void {
    if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === 'k') {
      event.preventDefault();
      this.searchInput?.nativeElement.focus();
    }
  }

  get userInitial(): string {
    const name = this.user?.name || 'A';
    return name.charAt(0).toUpperCase();
  }

  get searchResults(): SearchResult[] {
    const q = this.searchQuery.trim().toLowerCase();
    if (!q) return [];
    const camMatches: SearchResult[] = this.cameras
      .filter((c) =>
        `${c.id} ${c.name} ${c.location} ${c.zone}`.toLowerCase().includes(q)
      )
      .map((c) => ({
        label: `${c.id} · ${c.name}`,
        subtitle: `Camera · ${c.location} (${c.status})`,
        route: '/live-monitor',
        queryParams: { camera: c.id }
      }));

    const pageMatches = this.staticPages.filter((p) =>
      `${p.label} ${p.subtitle}`.toLowerCase().includes(q)
    );
    return [...camMatches, ...pageMatches].slice(0, 6);
  }

  selectSearchResult(item: SearchResult): void {
    this.searchQuery = '';
    this.searchFocused = false;
    this.router.navigate([item.route], { queryParams: item.queryParams });
  }

  onSearchBlur(): void {
    setTimeout(() => {
      this.searchFocused = false;
    }, 150);
  }

  onMenuClick(): void {
    this.menuClick.emit();
  }

  logout(): void {
    this.authService.logout();
  }
}
