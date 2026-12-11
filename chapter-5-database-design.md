# Chapter 5 Database Design

> Requirements covered: FR-05, NFR-02

## 5.1 Overview

The database is the persistence backbone of the restaurant reservation system. It holds user records, table resources, booking history, and business transactions. MySQL is the primary engine. SQLAlchemy maps objects onto tables, and Alembic handles versioned migrations. The structure stays traceable, reversible, and workable for parallel team development.

Four principles guide the design: normalization, minimal redundancy, concurrency tolerance, and controllable security. Functional requirements (FR) are met alongside the non-functional ones (NFR) — data consistency, concurrency safety, and recovery after failure.

What follows covers the layered protection scheme, the choice of isolation level, the core tables, and how the database behaves at runtime. No source code appears here. The discussion stays at the level of architecture and principle.

## 5.2 Three-Layer Protection

Peak hours put the system under real pressure: several users booking, querying, and updating table availability at the same moment. Three layers of protection are in place — model-layer validation, native database constraints, and transaction isolation. Each layer answers a different question. None of them can be dropped.

### 5.2.1 Layer One: Business Model Validation

This layer sits between the application service and the database. Pydantic schemas and service logic do the checking before anything reaches storage.

Its job:
- Reject malformed fields, null values, over-length strings, and bad parameters.
- Block requests that break business rules, such as booking a table that does not exist or forcing an illegal status change.
- Catch bad writes early so the database is not burdened with them.

Why it cannot be removed: without pre-validation, illegal and dirty requests flow straight into the database. Errors rise, I/O is wasted, and dirty rows get written. Even with strict table constraints, the system would report errors widely, slow down, and leave users with a poor experience.

### 5.2.2 Layer Two: Native Database Constraints

Here the enforcement is hard and structural: primary key uniqueness, not-null rules, foreign keys, enum limits, status field restrictions.

Its job:
- Keep every table structurally valid.
- Prevent null or duplicate primary keys and illegal status values.
- Preserve referential integrity between related tables.

Why it cannot be removed: application-side checks can be bypassed, and a code defect can silently disable them. Native constraints are the last structural guard before data lands. Without them, a single bug writes dirty, duplicated, or orphaned rows straight into the store, and the damage to business logic becomes permanent.

### 5.2.3 Layer Three: Transaction and Concurrency Isolation

This layer works at runtime. Transactions, isolation levels, and row-level locks handle conflicts that arrive from parallel users.

The problems it targets are exactly the ones a restaurant system faces:
- Two guests reserving the same table at once.
- Simultaneous updates to a table's availability flag.
- Concurrent booking writes that produce dirty reads, phantom reads, or one record overwriting another.

Why it cannot be removed: the first two layers only judge whether data is well-formed. They say nothing about competition between concurrent requests. Under peak load, and with no isolation, over-booking, corrupted status, overwritten data, and inconsistent booking records are inevitable. Each of those is a serious operational failure.

### 5.2.4 Architecture

```mermaid
graph TD
A[User Request] --> B[Layer 1: Model and Business Validation<br/>Parameter filtering, rule interception]
B --> C[Layer 2: Database Constraints<br/>Not-null, unique, foreign key, status limits]
C --> D[Layer 3: Transaction Isolation<br/>Concurrency control, locking, isolation level]
D --> E[Valid Data Persisted]
```

**Figure 5-1 Three-layer database protection architecture**

### 5.2.5 Why All Three Are Needed

Layer one blocks illegal requests and keeps load off the back end. Layer two keeps the data structure sound and stops structural dirty data at the source. Layer three settles concurrency and keeps high-load operations correct.

Together they close a loop: filtering up front, structural enforcement underneath, runtime protection in between. Take any one away and a gap opens, in ordinary use as much as at peak.

## 5.3 Isolation Level: READ COMMITTED

### 5.3.1 The Four Standard Levels

The SQL standard defines four: READ UNCOMMITTED, READ COMMITTED, REPEATABLE READ, SERIALIZABLE. They differ in tolerance for dirty reads, non-repeatable reads, and phantom reads, and in what they cost in performance.

### 5.3.2 Why READ COMMITTED

The system runs at READ COMMITTED. Four reasons.

**(1) Dirty reads are ruled out.** A booking system must never act on temporary state that has not committed or is about to roll back. Suppose guest A holds a table inside an open transaction and guest B reads that provisional "occupied" flag. A legitimate customer is then turned away for no reason. READ COMMITTED reads only committed, settled data. Dirty reads disappear, and table status reflects what actually happened.

**(2) It balances safety against throughput.** REPEATABLE READ and SERIALIZABLE are heavier. Locks are coarser, transactions block longer, and peak hours bring timeouts, lock waits, and lagging responses. A restaurant workload is high-query, high-concurrency, and made of short transactions. It does not need the strictest level. It needs fast reads, fast writes, and prompt lock release. READ COMMITTED delivers that while still excluding dirty reads.

**(3) It fits short transactions.** Booking, status updates, and table lookups all commit immediately. No transaction stays open long enough to read repeatedly over time. READ COMMITTED suits this pattern, keeps phantom-read trouble rare in practice, and performs best.

**(4) It is the industry norm.** Reservation, ticketing, and resource-contention systems on the web mostly settle on READ COMMITTED. It is the working standard where safety and performance have to coexist.

### 5.3.3 What Each Level Resolves

| Isolation problem   | Status                                           |
| ------------------- | ------------------------------------------------ |
| Dirty read          | Fully resolved                                   |
| Non-repeatable read | Tolerated; the system has no long repeated query |
| Phantom read        | Avoided through application logic                |

> NFR met: concurrency safety, throughput, and transaction stability all hold.

## 5.4 Core Tables

Three groups of tables: table resources, booking records, and system base data. Each table carries one responsibility and holds no avoidable duplication.

### 5.4.1 dining\_table

Stores zone, table number, seat count, and availability. This is the contended resource. All concurrency control and status protection center on it.

`is_active` handles listing and delisting in one flag. `zone` supports regional statistics and area-level analysis. `seats` matches a reservation to a group of a given size.

### 5.4.2 Booking Records

Holds the full booking stream, linking user, table, time slot, and status. The history stays auditable, which supports turnover and reservation-volume analysis.

### 5.4.3 Migration Management

Alembic carries schema changes. Every alteration is traceable, several people can work in parallel, and test and production databases stay aligned. Destructive drops are avoided and history is preserved.

## 5.5 Summary

This chapter sets out the database architecture: a three-layer protection scheme none of whose parts can be removed, the reasoning behind READ COMMITTED, the core tables, and the migration approach. FR and NFR are both satisfied. Security, concurrency performance, maintainability, and extensibility are balanced against the peak-hour booking workload the restaurant actually faces.
