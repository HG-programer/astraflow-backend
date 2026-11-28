import { Component, OnInit } from '@angular/core';
import { ActivatedRoute, Router } from '@angular/router';
import { AuthService } from 'src/app/core/services/auth.service';

@Component({
  selector: 'app-login',
  templateUrl: './login.component.html',
  styleUrls: ['./login.component.css']
})
export class LoginComponent implements OnInit {
  email = '';
  password = '';

  showPassword = false;
  rememberMe = false;

  isSubmitting = false;
  errorMessage = '';
  infoMessage = '';
  private returnUrl = '/dashboard';

  constructor(
    private authService: AuthService,
    private router: Router,
    private route: ActivatedRoute
  ) {}

  ngOnInit(): void {
    const queryReturn = this.route.snapshot.queryParamMap.get('returnUrl');
    if (queryReturn) {
      this.returnUrl = queryReturn;
    }
    if (this.route.snapshot.queryParamMap.get('registered')) {
      this.infoMessage = 'Account created. Sign in with your email and password.';
    }
    if (this.authService.isAuthenticated()) {
      this.router.navigateByUrl(this.returnUrl);
    }
  }

  togglePassword(): void {
    this.showPassword = !this.showPassword;
  }

  fillDemoCredentials(): void {
    this.email = 'admin@astraflow.ai';
    this.password = 'admin123';
  }

  login(): void {
    this.errorMessage = '';
    this.infoMessage = '';

    if (!this.email.trim() || !this.password.trim()) {
      this.errorMessage = 'Please enter your email and password.';
      return;
    }

    this.isSubmitting = true;
    this.authService.login(this.email.trim(), this.password, this.rememberMe).subscribe({
      next: () => {
        this.isSubmitting = false;
        this.router.navigateByUrl(this.returnUrl);
      },
      error: (err) => {
        this.isSubmitting = false;
        this.errorMessage = err?.error?.error || 'Unable to sign in. Verify backend is running on port 5000.';
      }
    });
  }

  goToSignup(): void {
    this.router.navigate(['/signup']);
  }

  goToForgotPassword(): void {
    this.router.navigate(['/forgot-password']);
  }
}
