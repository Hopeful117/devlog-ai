package com.hopeful117.devlogai.authorization;

import org.springframework.data.jpa.repository.JpaRepository;

import java.util.List;
import java.util.UUID;

public interface ProjectMembershipRepository extends JpaRepository<ProjectMembership, UUID> {
    boolean existsByPrincipalIdAndProjectIdAndRoleIn(
            String principalId, UUID projectId, Iterable<ProjectRole> roles);

    boolean existsByPrincipalIdAndProjectIdAndRole(
            String principalId, UUID projectId, ProjectRole role);

    List<ProjectMembership> findAllByPrincipalIdAndRoleIn(
            String principalId, Iterable<ProjectRole> roles);
}
