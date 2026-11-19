# Tarpaulin Course Management Tool
A REST API leveraging Google Cloud Platform services to simulate a college course manager. This was written as the portfolio project for Oregon State University's Cloud Application Development course. As such, it is comprised of multiple cloud development conventions, dependencies, and services.
## Technology Used
- Flask `3.1.3`
- Google Cloud Datastore `v2.23.0`
- Google Cloud Storage `v3.10.1`
- Auth0 and JWT
- Postman
## Getting Started
Using this project requires the following setup:
- Auth0 users
- Two Google Cloud Datastore kinds ([see Data Model](#data-model)) in the project's default database
- An accessible Google Cloud Storage photos bucket

Once these have been established, requests can be made to the REST API.
## Routes
| Endpoint | HTTP Method | Notes
| -------- | -------- | -------- |
| `/users/login` | POST | Logs in the user through Auth0 and gets a JWT token. |
| `/users` | GET | Gets a list of all users' `id`, `role`, and `sub` properties of kind `users`. |
| `/users/:user_id` | GET | Gets a user's `avatar_url`, `courses`, `id`, `role`, and `sub`. |
| `/users/:user_id/avatar` | POST | Creates or updates a user's avatar and uploads it to Google Cloud Storage. |
| `/users/:user_id/avatar` | GET | Downloads the user's avatar from Google Cloud Storage. |
| `/users/:user_id/avatar` | DELETE | Removes the user's avatar from Google Cloud Storage. |
| `/courses` | POST | Creates a course with the property values in the request body. |
| `/courses` | GET | Gets a paginated list of all courses. Optional query parameters can specify page bounds (e.g. `/courses?offset=3&limit=3`).  |
| `/courses/:course_id` | GET | Gets a course's information. |  
| `/courses/:course_id` | PATCH | Updates a course's properties given in the request body.  |
| `/courses/:course_id` | DELETE | Removes a course.  |
| `/courses/:course_id/students` | PATCH | Batch adds or removes students from a course. Student IDs present in the `add` JSON value are added; those present in the `remove` JSON value are removed. |
| `/courses/:course_id/students` | GET | Gets the list of all student IDs in a course. |
## Data Model
Below are the two kinds required by this project's data model in Datastore.
### Users
| Property | Data Type | Required? | Notes |
| -------- | -------- | -------- | -------- |
| `id` | Integer | - | Added automatically by Datastore |
| `avatar_name` | String | No | The name of the avatar file stored in the photos bucket |
| `role` | String | Yes | The user’s role (e.g. `student`, `admin`, `instructor`) |
| `sub` | String | Yes | The user’s JWT `sub` value for identification |
### Courses
| Property | Data Type | Required? | Notes |
| -------- | -------- | -------- | -------- |
| `id` | Integer | - | Added automatically by Datastore |
| `instructor_id` | Integer | No | The course’s instructor ID that corresponds to a user of the `instructor` role |
| `number` | Integer | Yes | The course number |
| `student_ids` | Array | No | The list of IDs of students enrolled in the course |
| `subject` | String | Yes | The course’s abbreviated subject (e.g. `CS`) |
| `term` | String | Yes | The term for the course (e.g. `fall-26`) |
| `title` | String | Yes | The name of the course |
