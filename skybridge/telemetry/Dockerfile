FROM debian:bookworm AS build
RUN apt-get update \
    && apt-get install -y --no-install-recommends g++ cmake make ca-certificates \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /src
COPY CMakeLists.txt .
COPY src src
COPY tests tests
RUN cmake -S . -B build -DCMAKE_BUILD_TYPE=Release \
    && cmake --build build -j2 \
    && ctest --test-dir build --output-on-failure

FROM debian:bookworm-slim
RUN useradd --system --uid 10001 telemetry
COPY --from=build /src/build/telemetry /usr/local/bin/telemetry
USER telemetry
ENV PORT=8200
EXPOSE 8200
ENTRYPOINT ["/usr/local/bin/telemetry"]
