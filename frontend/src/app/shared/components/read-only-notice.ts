import { Component, Input } from '@angular/core';

/** Tells a project reader why the actions of a page are missing. */
@Component({
  selector: 'app-read-only-notice',
  template: `
    <p class="read-only-notice" role="note" data-testid="read-only-notice">
      <strong>Read-only access.</strong> {{ message }}
    </p>
  `,
  styles: `
    .read-only-notice {
      margin: 0 0 1rem;
      padding: 0.8rem 1rem;
      border: 1px solid rgb(77 141 255 / 0.42);
      border-radius: var(--radius);
      background: rgb(77 141 255 / 0.09);
      color: var(--text-secondary);
    }
  `,
})
export class ReadOnlyNotice {
  @Input({ required: true }) message = '';
}
