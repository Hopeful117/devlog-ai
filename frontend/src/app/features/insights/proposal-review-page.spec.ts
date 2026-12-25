import { TestBed } from '@angular/core/testing';
import { ActivatedRoute, convertToParamMap, provideRouter } from '@angular/router';
import { of, Subject, throwError } from 'rxjs';
import { HttpErrorResponse } from '@angular/common/http';
import { ProposalReviewPage } from './proposal-review-page';
import { ProjectService } from '../projects/project.service';
import { InsightProposalService } from './insight-proposal.service';

describe('ProposalReviewPage', () => {
  const createItem = (overrides: Record<string, unknown> = {}) =>
    ({
      id: 'proposal-id',
      projectId: 'project-id',
      analysisId: 'analysis-id',
      sourceIndex: 0,
      type: 'INSIGHT',
      status: 'PROPOSED',
      payload: { title: 'Architecture', summary: 'Summary', rationale: 'Evidence' },
      confidence: 0.8,
      evidenceReferences: ['pom.xml'],
      facts: [],
      observations: [],
      decision: null,
      insight: null,
      createdAt: '2026-08-09T10:00:00Z',
      decidedAt: null,
      ...overrides,
    }) as const;
  const item = createItem();
  const review = {
    version: 'proposal-review-v2',
    analysisId: 'analysis-id',
    projectId: 'project-id',
    counts: { total: 1, pending: 1, accepted: 0, rejected: 0 },
    page: { number: 0, size: 10, totalPages: 1, hasPrevious: false, hasNext: false },
    items: [item],
  } as const;
  const getReview = vi.fn();
  const accept = vi.fn();
  const reject = vi.fn();
  const getAccess = vi.fn();
  beforeEach(async () => {
    getAccess.mockReset().mockReturnValue(of('owner'));
    getReview.mockReset().mockReturnValue(of(review));
    accept.mockReset().mockReturnValue(of({ id: 'v', proposalId: item.id, decision: 'ACCEPTED' }));
    reject.mockReset().mockReturnValue(of({ id: 'v', proposalId: item.id, decision: 'REJECTED' }));
    await TestBed.configureTestingModule({
      imports: [ProposalReviewPage],
      providers: [
        provideRouter([]),
        {
          provide: ActivatedRoute,
          useValue: { snapshot: { paramMap: convertToParamMap({ id: 'analysis-id' }) } },
        },
        { provide: ProjectService, useValue: { getAccess } },
        {
          provide: InsightProposalService,
          useValue: {
            getProposalReview: getReview,
            acceptProposal: accept,
            rejectProposal: reject,
          },
        },
      ],
    }).compileComponents();
  });
  function render() {
    const fixture = TestBed.createComponent(ProposalReviewPage);
    fixture.detectChanges();
    return fixture;
  }
  it('renders a sequential current-proposal workflow', () => {
    const fixture = render();
    expect(fixture.nativeElement.textContent).toContain('Sequential review');
    expect(fixture.nativeElement.textContent).toContain('Current queue state');
    expect(fixture.nativeElement.textContent).toContain('1 pending');
    expect(fixture.nativeElement.textContent).toContain('Architecture');
    expect(fixture.nativeElement.textContent).toContain('Only the project owner can decide');
  });
  it.each([
    ['reader', 'Only the project owner can accept or reject'],
    ['unknown', 'could not be checked'],
  ])('shows the proposal without a decision form with %s access', (access, message) => {
    getAccess.mockReturnValue(of(access));
    const fixture = render();
    expect(getAccess).toHaveBeenCalledWith('project-id');
    expect(fixture.nativeElement.querySelector('.decision-panel form')).toBeNull();
    expect(fixture.nativeElement.querySelector('.decision-panel button')).toBeNull();
    expect(fixture.nativeElement.textContent).toContain(message);
    expect(fixture.nativeElement.textContent).toContain('Summary');
  });
  it('prevents duplicate acceptance while pending', () => {
    const pending = new Subject();
    accept.mockReturnValue(pending);
    const fixture = render();
    const component = fixture.componentInstance;
    component.confirmation = 'ACCEPTED';
    component.decide(item);
    component.decide(item);
    expect(accept).toHaveBeenCalledTimes(1);
  });
  it('refreshes a conflict without retrying', () => {
    accept.mockReturnValue(throwError(() => new HttpErrorResponse({ status: 409 })));
    const fixture = render();
    const component = fixture.componentInstance;
    component.confirmation = 'ACCEPTED';
    component.decide(item);
    fixture.detectChanges();
    expect(accept).toHaveBeenCalledTimes(1);
    expect(getReview).toHaveBeenCalledTimes(2);
  });
  it('shows why Core refused a caller who does not own the project', () => {
    accept.mockReturnValue(
      throwError(
        () =>
          new HttpErrorResponse({
            status: 403,
            error: { message: 'Only the project owner can decide on this proposal.' },
          }),
      ),
    );
    const fixture = render();
    fixture.componentInstance.confirmation = 'ACCEPTED';
    fixture.componentInstance.decide(item);
    fixture.detectChanges();
    expect(fixture.nativeElement.querySelector('[role="alert"]').textContent).toContain(
      'Only the project owner can decide on this proposal.',
    );
    expect(getReview).toHaveBeenCalledTimes(1);
  });
  it.each([
    ['WEB', 'Decided in DevLog by the signed-in project owner'],
    [
      'CLIENT_CONFIRMED',
      'Confirmed in the MCP client, submitted by the agent: reviewer identity not verified',
    ],
    ['LEGACY', 'Older decision: reviewer identity not verified'],
  ])('shows the origin of a %s decision', (channel, expected) => {
    getReview.mockReturnValue(
      of({
        ...review,
        items: [
          createItem({
            status: 'REJECTED',
            decision: { id: 'v', decision: 'REJECTED', comment: null, channel },
          }),
        ],
      }),
    );
    expect(render().nativeElement.textContent).toContain(expected);
  });
  it('submits an acceptance without any reviewer identifier and resets the form', () => {
    const fixture = render();
    const component = fixture.componentInstance;
    component.form.controls.comment.setValue('  looks good  ');
    component.confirmation = 'ACCEPTED';
    component.decide(item);
    expect(accept).toHaveBeenCalledWith('proposal-id', {
      comment: 'looks good',
      insightSeverity: 'INFO',
    });
    expect(component.confirmation).toBeNull();
    expect(component.form.controls.comment.value).toBe('');
  });
  it('surfaces explicit success feedback after a decision', () => {
    const fixture = render();
    const component = fixture.componentInstance;
    component.confirmation = 'ACCEPTED';
    component.decide(item);
    fixture.detectChanges();

    expect(fixture.nativeElement.textContent).toContain(
      'Proposal accepted. The review queue has been refreshed.',
    );
  });
  it('advances automatically to the next pending proposal on the same page', () => {
    const decided = createItem({
      id: 'proposal-1',
      status: 'ACCEPTED',
      decidedAt: '2026-08-09T10:10:00Z',
    });
    const nextPending = createItem({
      id: 'proposal-2',
      payload: { title: 'Security', summary: 'Summary', rationale: 'Evidence' },
    });
    getReview
      .mockReturnValueOnce(
        of({
          ...review,
          counts: { total: 2, pending: 2, accepted: 0, rejected: 0 },
          items: [item, nextPending],
        }),
      )
      .mockReturnValue(
        of({
          ...review,
          counts: { total: 2, pending: 1, accepted: 1, rejected: 0 },
          items: [decided, nextPending],
        }),
      );

    const fixture = render();
    const component = fixture.componentInstance;
    component.confirmation = 'ACCEPTED';
    component.decide(item);
    fixture.detectChanges();

    expect(component.currentId).toBe('proposal-2');
    expect(fixture.nativeElement.textContent).toContain('Security');
  });
  it('advances to the next page when pending proposals remain later in the queue', () => {
    const decided = createItem({
      id: 'proposal-1',
      status: 'ACCEPTED',
      decidedAt: '2026-08-09T10:10:00Z',
    });
    const nextPagePending = createItem({
      id: 'proposal-2',
      payload: { title: 'Performance', summary: 'Summary', rationale: 'Evidence' },
    });
    getReview
      .mockReturnValueOnce(
        of({
          ...review,
          counts: { total: 2, pending: 1, accepted: 1, rejected: 0 },
          page: { number: 0, size: 10, totalPages: 2, hasPrevious: false, hasNext: true },
          items: [decided],
        }),
      )
      .mockReturnValueOnce(
        of({
          ...review,
          counts: { total: 2, pending: 1, accepted: 1, rejected: 0 },
          page: { number: 1, size: 10, totalPages: 2, hasPrevious: true, hasNext: false },
          items: [nextPagePending],
        }),
      );

    const fixture = render();
    fixture.detectChanges();

    expect(getReview).toHaveBeenNthCalledWith(1, 'analysis-id', 0, 10);
    expect(getReview).toHaveBeenNthCalledWith(2, 'analysis-id', 1, 10);
    expect(fixture.componentInstance.currentId).toBe('proposal-2');
    expect(fixture.nativeElement.textContent).toContain('Performance');
  });
  it('rejects a proposal without any reviewer identifier', () => {
    const fixture = render();
    const component = fixture.componentInstance;
    component.confirmation = 'REJECTED';
    component.decide(item);
    expect(reject).toHaveBeenCalledWith('proposal-id', {
      comment: null,
    });
    expect(reject).toHaveBeenCalledTimes(1);
  });
  it('marks the form touched instead of submitting when invalid', () => {
    const fixture = render();
    const component = fixture.componentInstance;
    component.form.controls.comment.setValue('x'.repeat(2001));
    component.confirmation = 'ACCEPTED';
    component.decide(item);
    expect(accept).not.toHaveBeenCalled();
    expect(component.form.controls.comment.touched).toBe(true);
  });
  it('surfaces an error when the review fails to load', () => {
    getReview.mockReturnValue(throwError(() => new HttpErrorResponse({ status: 500 })));
    const fixture = render();
    fixture.detectChanges();
    expect(fixture.nativeElement.querySelector('[role="alert"]')).toBeTruthy();
  });
  it('select and current expose the active proposal', () => {
    const fixture = render();
    const component = fixture.componentInstance;
    const other = { ...item, id: 'other-id' };
    component.select(other);
    expect(component.current([other, item])).toBe(other);
  });
  it('shows explicit completion when no pending proposals remain', () => {
    getReview.mockReturnValue(
      of({
        ...review,
        counts: { total: 1, pending: 0, accepted: 1, rejected: 0 },
        items: [createItem({ status: 'ACCEPTED', decidedAt: '2026-08-09T10:10:00Z' })],
      }),
    );
    const fixture = render();
    fixture.detectChanges();
    expect(fixture.nativeElement.textContent).toContain('Review complete');
    expect(fixture.nativeElement.textContent).toContain('no remaining pending review work');
  });
});
