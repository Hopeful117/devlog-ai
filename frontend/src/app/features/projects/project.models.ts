/** Role of the signed-in user, as recorded by Core. */
export type ProjectRole = 'PROJECT_OWNER' | 'PROJECT_READER';

export type ProjectStatus = 'ACTIVE' | 'ARCHIVED' | 'PAUSED';

interface ProjectFields {
  readonly id: string;
  readonly name: string;
  readonly slug: string;
  readonly description: string | null;
  readonly status: ProjectStatus;
  readonly createdAt: string;
  readonly updatedAt: string;
  readonly role?: ProjectRole | null;
}

/** `unknown` when the project could not be read: nothing may then be offered as writable. */
export type ProjectAccess = 'owner' | 'reader' | 'unknown';

/** Presentation only: Core checks every write again. A missing role is never treated as ownership. */
export function canWriteProject(project: Pick<ProjectFields, 'role'>): boolean {
  return project.role === 'PROJECT_OWNER';
}

// The backend currently returns ProjectResponse for both endpoints. Keeping
// semantic types here lets either contract evolve without leaking HTTP DTOs
// into components as untyped values.
export interface ProjectSummary extends ProjectFields {}

export interface ProjectDetail extends ProjectFields {}

export interface CreateProjectRequest {
  readonly name: string;
  readonly description?: string;
}

export interface UpdateProjectRequest {
  readonly name?: string;
  readonly description?: string;
}
