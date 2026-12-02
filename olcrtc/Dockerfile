FROM golang:1.26-alpine AS build
WORKDIR /src
COPY src/go.mod src/go.sum ./
RUN go mod download
COPY src/ .
RUN CGO_ENABLED=0 go build -trimpath -ldflags "-s -w" -o /out/olcrtc ./cmd/olcrtc

FROM alpine:3.20
RUN apk add --no-cache ca-certificates tzdata && adduser -D -u 10001 olc
COPY --from=build /out/olcrtc /usr/local/bin/olcrtc
USER olc
WORKDIR /cfg
ENTRYPOINT ["/usr/local/bin/olcrtc"]
