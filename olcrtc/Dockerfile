# Сборка olcRTC из исходников в этом репозитории (зависимости в src/vendor, интернет при сборке Go не нужен)
FROM golang:1.26-alpine AS build
WORKDIR /src
COPY src/ .
RUN CGO_ENABLED=0 go build -mod=vendor -trimpath -ldflags "-s -w" -o /out/olcrtc ./cmd/olcrtc

FROM alpine:3.20
RUN apk add --no-cache ca-certificates tzdata && adduser -D -u 10001 olc
COPY --from=build /out/olcrtc /usr/local/bin/olcrtc
USER olc
WORKDIR /cfg
ENTRYPOINT ["/usr/local/bin/olcrtc"]
