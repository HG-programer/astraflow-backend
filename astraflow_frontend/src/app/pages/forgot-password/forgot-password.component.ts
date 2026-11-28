import { Component } from '@angular/core';
import { Router } from '@angular/router';
import { AuthService } from 'src/app/core/services/auth.service';

@Component({
  selector: 'app-forgot-password',
  templateUrl: './forgot-password.component.html',
  styleUrls: ['./forgot-password.component.css']
})
export class ForgotPasswordComponent {
  email = '';
  isSubmitting = false;
  submitted = false;
  errorMessage = '';
  generatedToken: string | null = null;

  constructor(
    private authService: AuthService,
    private router: Router
  ) {}

  sendResetLink(): void {
    this.errorMessage = '';
    if (!this.email.trim()) {
      this.errorMessage = 'Please enter your email address.';
      return;
    }

    this.isSubmitting = true;
    this.authService.forgotPassword(this.email.trim()).subscribe({
      next: (res) => {
        this.isSubmitting = false;
        this.submitted = true;
        this.generatedToken = res?.resetToken || null;
      },
      error: (err) => {
        this.isSubmitting = false;
        this.errorMessage = err?.error?.error || 'Failed to request password reset.';
      }
    });
  }

  openResetForm(): void {
    this.router.navigate(['/reset-password'], {
      queryParams: this.generatedToken ? { token: this.generatedToken } : {}
    });
  }

  backToLogin(): void {
    this.router.navigate(['/login']);
  }
}
