import { TestBed } from '@angular/core/testing';
import { of, throwError } from 'rxjs';

import { OutputAllowancePanel } from './output-allowance-panel';
import { OutputAllowanceService } from './output-allowance.service';

describe('OutputAllowancePanel', () => {
  const allowance = {
    value: 2500,
    source: 'CONFIGURED' as const,
    operator: true,
    minimum: 256,
    maximum: 32768,
  };
  const service = {
    get: vi.fn(() => of(allowance)),
    history: vi.fn(() => of([])),
    change: vi.fn(() => of(allowance)),
  };

  async function render() {
    await TestBed.configureTestingModule({
      imports: [OutputAllowancePanel],
      providers: [{ provide: OutputAllowanceService, useValue: service }],
    }).compileComponents();
    const fixture = TestBed.createComponent(OutputAllowancePanel);
    fixture.detectChanges();
    await fixture.whenStable();
    fixture.detectChanges();
    return fixture;
  }

  beforeEach(() => {
    vi.clearAllMocks();
    service.get.mockReturnValue(of(allowance));
    service.change.mockReturnValue(of(allowance));
  });

  it('saves a new value with the value that was shown', async () => {
    const fixture = await render();
    fixture.componentInstance.draft.set(6000);

    await fixture.componentInstance.save();

    expect(service.change).toHaveBeenCalledWith(6000, 2500);
    expect(fixture.componentInstance.notice()).toContain('Saved');
  });

  it('does not send an unchanged or out of range value', async () => {
    const fixture = await render();
    for (const value of [2500, 100, 40000, null]) {
      fixture.componentInstance.draft.set(value);
      await fixture.componentInstance.save();
    }

    expect(service.change).not.toHaveBeenCalled();
  });

  it('reports a refusal', async () => {
    service.change.mockReturnValue(throwError(() => new Error('403')));
    const fixture = await render();
    fixture.componentInstance.draft.set(6000);

    await fixture.componentInstance.save();

    expect(fixture.componentInstance.error()).toContain('not changed');
  });

  it('shows no form and reads no history for anyone but the operator', async () => {
    service.get.mockReturnValue(of({ ...allowance, operator: false }));
    const fixture = await render();

    expect(fixture.nativeElement.querySelector('form')).toBeNull();
    expect(service.history).not.toHaveBeenCalled();
  });
});
