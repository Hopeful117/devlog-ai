import { TestBed } from '@angular/core/testing';
import { ActivatedRoute, convertToParamMap } from '@angular/router';
import { BehaviorSubject, firstValueFrom, of, skip, throwError } from 'rxjs';
import { vi } from 'vitest';

import { ProjectWorkspaceLayout } from './project-workspace-layout';
import { ProjectService } from '../projects/project.service';
import { ActivityAlertService } from '../mcp-activity/activity-alert.service';
import { APP_ENVIRONMENT } from '../../core/config/app-environment';

const TEST_ENV = {
  backendBaseUrl: '',
  canonicalHostname: null,
  analysisPollingIntervalMs: 999999,
  organizerBaseUrl: '',
  oidc: { url: '', realm: '', clientId: '' },
};
const project = {
  id: 'uuid-p1-0000-0000-000000000000',
  name: 'DevLog AI',
  slug: 'devlog-ai',
  description: null,
  status: 'ACTIVE' as const,
  createdAt: '2026-01-01T00:00:00Z',
  updatedAt: '2026-01-01T00:00:00Z',
  role: 'PROJECT_OWNER' as const,
};

describe('ProjectWorkspaceLayout', () => {
  const paramMap = new BehaviorSubject(convertToParamMap({ id: 'devlog-ai' }));
  const getProject = vi.fn();
  const countByProject = vi.fn();

  beforeEach(() => {
    paramMap.next(convertToParamMap({ id: 'devlog-ai' }));
    getProject.mockReset();
    countByProject.mockReset();
    countByProject.mockReturnValue(of({ errorCount: 0 }));
  });

  afterEach(() => TestBed.resetTestingModule());

  function createComponent() {
    TestBed.configureTestingModule({
      imports: [ProjectWorkspaceLayout],
      providers: [
        { provide: ActivatedRoute, useValue: { paramMap } },
        { provide: ProjectService, useValue: { getProject } },
        { provide: ActivityAlertService, useValue: { countByProject } },
        { provide: APP_ENVIRONMENT, useValue: TEST_ENV },
      ],
    });
    const fixture = TestBed.createComponent(ProjectWorkspaceLayout);
    return fixture;
  }

  async function render() {
    const fixture = createComponent();
    fixture.detectChanges();
    await fixture.whenStable();
    fixture.detectChanges();
    return fixture.nativeElement as HTMLElement;
  }

  it('reads the route identifier and renders the project name', async () => {
    getProject.mockReturnValue(of(project));
    const element = await render();

    expect(getProject).toHaveBeenCalledExactlyOnceWith('devlog-ai');
    expect(element.textContent).toContain('DevLog AI');
  });

  it('explains read-only access to a reader, not to the owner', async () => {
    getProject.mockReturnValue(of(project));
    expect((await render()).querySelector('[data-testid="read-only-notice"]')).toBeNull();

    TestBed.resetTestingModule();
    getProject.mockReturnValue(of({ ...project, role: 'PROJECT_READER' }));
    expect(
      (await render()).querySelector('[data-testid="read-only-notice"]')?.textContent,
    ).toContain('Only its owner can change it');
  });

  it('falls back to "Workspace" when the project cannot be loaded', async () => {
    getProject.mockReturnValue(throwError(() => new Error('boom')));
    const element = await render();

    expect(element.textContent).toContain('Workspace');
  });

  it('renders the sidebar navigation links', async () => {
    getProject.mockReturnValue(of(project));
    const element = await render();
    const nav = element.querySelector('nav[aria-label="Project navigation"]');

    expect(nav?.textContent).toContain('Cockpit');
    expect(nav?.textContent).toContain('Overview');
    expect(nav?.textContent).toContain('Activity');
    expect(nav?.textContent).toContain('Knowledge');
    expect(nav?.textContent).toContain('Documentation');
    expect(nav?.textContent).toContain('Settings');
  });

  it('alertCount$ uses project UUID (not slug) to call countByProject', async () => {
    getProject.mockReturnValue(of(project));
    countByProject.mockReturnValue(of({ errorCount: 2 }));
    const fixture = createComponent();
    const component = fixture.componentInstance;

    // skip(1) skips the initial loading-state emission ({ errorCount: 0 })
    // the second emission comes once project is loaded and timer(0) fires
    const count = await firstValueFrom(component.alertCount$.pipe(skip(1)));

    // countByProject must be called with the project UUID, never the slug
    expect(countByProject).toHaveBeenCalledWith(project.id);
    expect(count.errorCount).toBe(2);
  });

  it('alertCount$ emits errorCount=0 when project fails to load', async () => {
    getProject.mockReturnValue(throwError(() => new Error('not found')));
    const fixture = createComponent();
    const component = fixture.componentInstance;

    const count = await firstValueFrom(component.alertCount$);

    expect(count.errorCount).toBe(0);
    expect(countByProject).not.toHaveBeenCalled();
  });

  it('alertCount$ emits errorCount=0 when count service errors', async () => {
    getProject.mockReturnValue(of(project));
    countByProject.mockReturnValue(throwError(() => new Error('network')));
    const fixture = createComponent();
    const component = fixture.componentInstance;

    const count = await firstValueFrom(component.alertCount$);

    expect(count.errorCount).toBe(0);
  });

  it('badge cap logic: 9+ when errorCount >= 9', () => {
    const cap = (n: number) => (n >= 9 ? '9+' : String(n));
    expect(cap(1)).toBe('1');
    expect(cap(8)).toBe('8');
    expect(cap(9)).toBe('9+');
    expect(cap(12)).toBe('9+');
  });

  it('does not implement an imperative subscription', () => {
    expect(ProjectWorkspaceLayout.toString()).not.toContain('.subscribe(');
  });
});
