FROM eclipse-temurin:21-jdk-jammy AS build

WORKDIR /workspace
COPY backend/.mvn/ .mvn/
COPY backend/mvnw ./mvnw
COPY pom.xml ./pom.xml
COPY devlog-contracts/pom.xml devlog-contracts/pom.xml
COPY backend/pom.xml backend/pom.xml
COPY mcp-server/pom.xml mcp-server/pom.xml
COPY devlog-contracts/src/ devlog-contracts/src/
COPY backend/src/ backend/src/
COPY mcp-server/src/ mcp-server/src/

# MCP tests run on the separate read-only runner. This build has no host
# mounts, Docker socket, checkout credentials, or publication token.
RUN --mount=type=cache,target=/root/.m2 bash ./mvnw --version \
    && bash ./mvnw -pl mcp-server -am package -DskipTests -B \
    && set -- mcp-server/target/mcp-server-*.jar \
    && test "$#" = 1 \
    && cp "$1" ./devlog-mcp.jar

FROM scratch
COPY --from=build /workspace/devlog-mcp.jar /devlog-mcp.jar
