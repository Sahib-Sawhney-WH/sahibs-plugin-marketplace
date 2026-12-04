# Go & Java (Spring Boot 4) Dapr Building Blocks Reference

## Part 1: Go (`github.com/dapr/go-sdk`)

### Setup
```bash
go get github.com/dapr/go-sdk@latest
```

### Go HTTP Service + Client (State, Pub/Sub, Service Invocation, Jobs)
```go
package main

import (
	"context"
	"encoding/json"
	"log"
	"net/http"
	"os"

	dapr "github.com/dapr/go-sdk/client"
	"github.com/dapr/go-sdk/service/common"
	daprd "github.com/dapr/go-sdk/service/http"
	"google.golang.org/protobuf/types/known/anypb"
	"google.golang.org/protobuf/types/known/wrapperspb"
)

type Order struct {
	OrderID     string `json:"orderId"`
	AmountCents int    `json:"amountCents"`
}

func main() {
	port := os.Getenv("APP_PORT")
	if port == "" {
		port = "8080"
	}

	daprClient, err := dapr.NewClient()
	if err != nil {
		log.Fatalf("dapr client init failed: %v", err)
	}
	defer daprClient.Close()

	svc := daprd.NewService(":" + port)

	// Pub/Sub subscription handler (return retry=true for transient errors, false to ACK/DROP)
	sub := &common.Subscription{
		PubsubName:      "pubsub",
		Topic:           "orders",
		Route:           "/events/orders",
		DeadLetterTopic: "orders-dlq",
	}
	if err := svc.AddTopicEventHandler(sub, func(ctx context.Context, e *common.TopicEvent) (retry bool, err error) {
		var order Order
		if err := e.Struct(&order); err != nil {
			log.Printf("poison payload, dropping: %v", err)
			return false, err // Non-nil err + retry=false -> DROP (dead-lettered if configured)
		}
		log.Printf("processed order %s (%d cents)", order.OrderID, order.AmountCents)
		return false, nil // ACK SUCCESS
	}); err != nil {
		log.Fatal(err)
	}

	// Service invocation handler + State + Publish + Jobs
	if err := svc.AddServiceInvocationHandler("orders", func(ctx context.Context, in *common.InvocationEvent) (*common.Content, error) {
		if err := daprClient.SaveState(ctx, "statestore", "latest-order", in.Data, map[string]string{"contentType": "application/json"}); err != nil {
			return nil, err
		}
		if err := daprClient.PublishEvent(ctx, "pubsub", "orders", in.Data, dapr.PublishEventWithContentType("application/json")); err != nil {
			return nil, err
		}
		jobData, _ := anypb.New(wrapperspb.String(string(in.Data)))
		job := daprClient.NewJob("audit-latest-order", daprClient.WithJobDueTime("1m"), daprClient.WithJobData(jobData))
		_ = daprClient.ScheduleJob(ctx, job) // GA `/v1.0/jobs` in Dapr 1.18+ (`ScheduleJobAlpha1` on older SDKs)

		out, _ := json.Marshal(map[string]string{"status": "saved"})
		return &common.Content{Data: out, ContentType: "application/json"}, nil
	}); err != nil {
		log.Fatal(err)
	}

	// Job trigger handler
	if err := svc.AddJobEventHandler("audit-latest-order", func(ctx context.Context, j *common.JobEvent) error {
		log.Printf("job %s fired", j.JobType)
		return nil
	}); err != nil {
		log.Fatal(err)
	}

	if err := svc.Start(); err != nil && err != http.ErrServerClosed {
		log.Fatal(err)
	}
}
```

---

## Part 2: Java with Spring Boot 4 (`io.dapr.spring:dapr-spring-bom:1.19.1+`)

### Maven `pom.xml` Essentials (JDK 17+)
```xml
<parent>
  <groupId>org.springframework.boot</groupId>
  <artifactId>spring-boot-starter-parent</artifactId>
  <version>4.0.8</version>
</parent>

<dependencyManagement>
  <dependencies>
    <dependency>
      <groupId>io.dapr.spring</groupId>
      <artifactId>dapr-spring-bom</artifactId>
      <version>1.19.1</version>
      <type>pom</type>
      <scope>import</scope>
    </dependency>
  </dependencies>
</dependencyManagement>

<dependencies>
  <dependency>
    <groupId>org.springframework.boot</groupId>
    <artifactId>spring-boot-starter-webmvc</artifactId>
  </dependency>
  <dependency>
    <groupId>io.dapr.spring</groupId>
    <artifactId>dapr-spring-boot-starter</artifactId>
  </dependency>
</dependencies>
```

### Spring Boot Controller + Verified Java SDK Gotchas
1. **Raw Payload Key**: In `@Topic(metadata = "{\"rawPayload\": \"true\"}")`, never write `isRawPayload` - `DaprBeanPostProcessor` forwards the JSON verbatim and `daprd` only reads `rawPayload`.
2. **`DaprMessagingTemplate` Default TTL**: `DaprMessagingTemplate` sets a short 10-second message TTL unless overridden; prefer `DaprClient.publishEvent(...)` when broker queue residency can exceed 10s.
3. **Explicit `TopicEventResponse`**: Return `TopicEventResponseStatus.SUCCESS`, `RETRY`, or `DROP` (`DROP` routes to `deadLetterTopic`).

```java
package com.example.orders;

import io.dapr.Topic;
import io.dapr.client.DaprClient;
import io.dapr.client.domain.CloudEvent;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.*;
import java.util.Map;

@RestController
public class OrderController {
  private final DaprClient daprClient;

  public OrderController(DaprClient daprClient) {
    this.daprClient = daprClient;
  }

  @PostMapping("/orders")
  public ResponseEntity<Map<String, String>> createOrder(@RequestBody OrderEvent order) {
    daprClient.saveState("statestore", "order:" + order.orderId(), order).block();
    daprClient.publishEvent("pubsub", "orders", order).block();
    return ResponseEntity.status(201).body(Map.of("orderId", order.orderId()));
  }

  @Topic(name = "orders", pubsubName = "pubsub", deadLetterTopic = "orders-dlq")
  @PostMapping("/events/orders")
  public ResponseEntity<Map<String, String>> onOrder(@RequestBody CloudEvent<OrderEvent> event) {
    OrderEvent data = event.getData();
    if (data == null || data.amountCents() <= 0) {
      return ResponseEntity.ok(Map.of("status", "DROP"));
    }
    return ResponseEntity.ok(Map.of("status", "SUCCESS"));
  }
}

record OrderEvent(String orderId, int amountCents) {}
```
