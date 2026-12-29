import { HttpErrorResponse } from '@angular/common/http';
import { TestBed } from '@angular/core/testing';
import { of, throwError } from 'rxjs';
import { ProjectFollowUpSection } from './project-follow-up-section';
import { FollowUpStep } from './project-freshness.models';
import { ProjectFreshnessService } from './project-freshness.service';

const ok = (step: FollowUpStep['step']): FollowUpStep => ({
  step,
  state: 'OK',
  code: null,
  since: null,
  attempts: null,
  nextAttemptAt: null,
  action: 'NONE',
});

describe('ProjectFollowUpSection', () => {
  const getOverview = vi.fn();
  const importHistory = vi.fn();
  const startAdrIndex = vi.fn();

  function overview(...steps: FollowUpStep[]) {
    return of({ followUp: [{ sourceId: 'source-1', sourceName: 'Core', steps }] });
  }

  async function render(canWrite = true) {
    await TestBed.configureTestingModule({
      imports: [ProjectFollowUpSection],
      providers: [
        {
          provide: ProjectFreshnessService,
          useValue: { getOverview, importHistory, startAdrIndex },
        },
      ],
    }).compileComponents();
    const fixture = TestBed.createComponent(ProjectFollowUpSection);
    fixture.componentRef.setInput('projectId', 'project-1');
    fixture.componentRef.setInput('canWrite', canWrite);
    fixture.detectChanges();
    await fixture.whenStable();
    fixture.detectChanges();
    return fixture;
  }

  beforeEach(() => {
    getOverview.mockReset();
    importHistory.mockReset().mockReturnValue(of({}));
    startAdrIndex.mockReset().mockReturnValue(of({}));
  });
  afterEach(() => TestBed.resetTestingModule());

  it('says when everything is up to date and starts nothing', async () => {
    getOverview.mockReturnValue(overview(ok('OBSERVE'), ok('IMPORT'), ok('ADR_INDEX')));
    const element = (await render()).nativeElement as HTMLElement;
    expect(element.textContent).toContain('Nothing needs attention.');
    expect(element.querySelector('button')).toBeNull();
    expect(importHistory).not.toHaveBeenCalled();
    expect(startAdrIndex).not.toHaveBeenCalled();
  });

  it('explains a retry without asking for anything', async () => {
    getOverview.mockReturnValue(
      overview({
        ...ok('IMPORT'),
        state: 'RETRYING',
        code: 'GIT_TIMEOUT',
        since: '2026-12-28T00:00:00Z',
        attempts: 1,
        nextAttemptAt: '2026-12-28T00:05:00Z',
      }),
    );
    const element = (await render()).nativeElement as HTMLElement;
    expect(element.textContent).toContain('Git took too long to answer. DevLog will try again.');
    expect(element.textContent).toContain('1 failed attempt.');
    expect(element.querySelector('button')).toBeNull();
  });

  it('lets the owner start the import and the index, then reads the state again', async () => {
    getOverview.mockReturnValueOnce(
      overview(
        { ...ok('IMPORT'), state: 'ATTENTION', code: 'INTERNAL', action: 'IMPORT_AGAIN' },
        {
          ...ok('ADR_INDEX'),
          state: 'ATTENTION',
          code: 'EMBEDDING_FAILED',
          action: 'CHECK_CONFIGURATION',
        },
      ),
    );
    const fixture = await render();
    const element = fixture.nativeElement as HTMLElement;
    const buttons = element.querySelectorAll('button');
    expect([...buttons].map((button) => button.textContent?.trim())).toEqual([
      'Import history',
      'Start index',
    ]);
    getOverview.mockReturnValue(overview(ok('IMPORT')));
    buttons[1].click();
    expect(startAdrIndex).toHaveBeenCalledWith('project-1', 'source-1');
    fixture.componentInstance.run('import', 'source-1');
    expect(importHistory).toHaveBeenCalledWith('source-1');
    fixture.detectChanges();
    expect(element.textContent).toContain('Nothing needs attention.');
  });

  it('gives a reader the explanation without a button', async () => {
    getOverview.mockReturnValue(
      overview({
        ...ok('ADR_INDEX'),
        state: 'ATTENTION',
        code: 'INDEX_NOT_STARTED',
        action: 'START_INDEX',
      }),
    );
    const element = (await render(false)).nativeElement as HTMLElement;
    expect(element.textContent).toContain(
      'No index was started for this version. Start the index.',
    );
    expect(element.querySelector('button')).toBeNull();
  });

  it('offers no button when starting again cannot help', async () => {
    getOverview.mockReturnValue(
      overview(
        {
          ...ok('IMPORT'),
          state: 'ATTENTION',
          code: 'HISTORY_DIVERGED',
          action: 'REVIEW_HISTORY',
        },
        { ...ok('OBSERVE'), state: 'DISABLED' },
        { ...ok('ADR_INDEX'), state: 'WAITING' },
      ),
    );
    const element = (await render()).nativeElement as HTMLElement;
    expect(element.textContent).toContain('The Git history was rewritten.');
    expect(element.textContent).toContain('Automatic follow-up is off.');
    expect(element.textContent).toContain('Waiting for the previous step.');
    expect(element.querySelector('button')).toBeNull();
  });

  it('keeps the state visible when an action is refused, and reports an unreadable state', async () => {
    getOverview.mockReturnValue(
      overview({
        ...ok('ADR_INDEX'),
        state: 'ATTENTION',
        code: 'INDEX_NOT_STARTED',
        action: 'START_INDEX',
      }),
    );
    startAdrIndex.mockReturnValue(throwError(() => new HttpErrorResponse({ status: 409 })));
    const fixture = await render();
    const element = fixture.nativeElement as HTMLElement;
    element.querySelector('button')?.click();
    fixture.detectChanges();
    expect(element.querySelector('[role="alert"]')).not.toBeNull();
    expect(element.textContent).toContain('No index was started for this version.');

    getOverview.mockReturnValue(throwError(() => new HttpErrorResponse({ status: 0 })));
    fixture.componentInstance.run('import', 'source-1');
    fixture.detectChanges();
    expect(element.textContent).toContain('unavailable');
  });
});
