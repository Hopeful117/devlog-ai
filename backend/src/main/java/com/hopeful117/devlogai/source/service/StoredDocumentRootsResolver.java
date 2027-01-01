package com.hopeful117.devlogai.source.service;

import com.hopeful117.devlogai.repositorycontext.DocumentRoots;
import com.hopeful117.devlogai.repositorycontext.DocumentRootsResolver;
import com.hopeful117.devlogai.source.repository.SourceRepository;
import lombok.RequiredArgsConstructor;
import org.springframework.stereotype.Component;

import java.util.UUID;

@Component
@RequiredArgsConstructor
class StoredDocumentRootsResolver implements DocumentRootsResolver {

    private final SourceRepository sources;

    @Override
    public DocumentRoots rootsFor(UUID sourceId) {
        return sources.findById(sourceId)
                .map(source -> new DocumentRoots(source.getAdrRoot(), source.getStoryRoot()))
                .orElse(DocumentRoots.DEFAULT);
    }
}
