import { DatePipe } from '@angular/common';
import { Component, inject, OnInit, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { firstValueFrom } from 'rxjs';

import {
  OutputAllowance,
  OutputAllowanceChange,
  OutputAllowanceService,
} from './output-allowance.service';

/** Installation-wide setting. Core decides who may change it; the hidden form is no protection. */
@Component({
  selector: 'app-output-allowance-panel',
  imports: [DatePipe, FormsModule],
  templateUrl: './output-allowance-panel.html',
  styleUrl: './simple-ai-configuration-page.scss',
})
export class OutputAllowancePanel implements OnInit {
  private readonly service = inject(OutputAllowanceService);

  readonly allowance = signal<OutputAllowance | null>(null);
  readonly history = signal<OutputAllowanceChange[]>([]);
  readonly draft = signal<number | null>(null);
  readonly busy = signal(false);
  readonly error = signal('');
  readonly notice = signal('');

  ngOnInit(): void {
    void this.load();
  }

  valid(): boolean {
    const value = this.draft();
    const allowance = this.allowance();
    return (
      !!allowance &&
      value !== null &&
      Number.isInteger(value) &&
      value >= allowance.minimum &&
      value <= allowance.maximum &&
      value !== allowance.value
    );
  }

  async save(): Promise<void> {
    const value = this.draft();
    if (!this.valid() || value === null) return;
    this.busy.set(true);
    this.error.set('');
    this.notice.set('');
    try {
      await firstValueFrom(this.service.change(value, this.allowance()?.value ?? null));
      await this.load();
      this.notice.set('Saved. It applies from the next request.');
    } catch {
      await this.load();
      this.error.set('The value was not changed. Check it and try again.');
    } finally {
      this.busy.set(false);
    }
  }

  private async load(): Promise<void> {
    try {
      const allowance = await firstValueFrom(this.service.get());
      this.allowance.set(allowance);
      this.draft.set(allowance.value);
      this.history.set(allowance.operator ? await firstValueFrom(this.service.history()) : []);
    } catch {
      this.error.set('The setting could not be read.');
    }
  }
}
