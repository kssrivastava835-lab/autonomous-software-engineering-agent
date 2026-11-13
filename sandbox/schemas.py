# File: sandbox/schemas.py

from pathlib import Path
from typing import Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StrictInt,
    StrictStr,
    field_validator,
)


class TestExecutionRequest(BaseModel):
    """Validated request for executing repository tests in Docker."""

    model_config = ConfigDict(
        extra="forbid",
        validate_assignment=True,
    )

    repository_path: Path

    command: list[StrictStr] = Field(
        default_factory=lambda: [
            "python",
            "-m",
            "pytest",
            "-q",
        ]
    )

    timeout_seconds: StrictInt = Field(
        default=300,
        ge=1,
        le=1800,
        description="Maximum execution time in seconds.",
    )

    @field_validator("command")
    @classmethod
    def validate_command(cls, command: list[str]) -> list[str]:
        if not command:
            raise ValueError("Command cannot be empty.")

        if any(not argument.strip() for argument in command):
            raise ValueError("Command arguments cannot be empty.")

        return command


class TestExecutionResult(BaseModel):
    """Structured result returned by the Docker test runner."""

    model_config = ConfigDict(
        extra="forbid",
        validate_assignment=True,
    )

    status: Literal[
        "passed",
        "failed",
        "timed_out",
        "error",
    ]

    exit_code: StrictInt | None = None

    duration_seconds: float = Field(ge=0)

    stdout: str = ""
    stderr: str = ""

    tests_collected: StrictInt | None = Field(default=None, ge=0)
    tests_passed: StrictInt | None = Field(default=None, ge=0)
    tests_failed: StrictInt | None = Field(default=None, ge=0)
    tests_skipped: StrictInt | None = Field(default=None, ge=0)

    error_message: str | None = None

'''

1. Pydantic Schemas kya hote hain?
Imagine karo hamara Autonomous Software Engineering Agent kisi GitHub repository mein code changes karta hai. Ab usko check karna hai ki generated code sahi hai ya nahi.

Uske liye agent Docker container mein tests execute karega.

Lekin Docker runner ko kaise pata chalega:
- Kaunsi repository test karni hai?
- Kaunsi command execute karni hai?
- Maximum kitni der execute karna hai?
- Tests pass hue ya fail?
- Kitne tests pass hue?
- Kya error aaya?
In sab cheezon ke liye humein ek fixed structure chahiye.

Isi structure ko hum Schema / Contract kehte hain.
Our data flow
Code Generation Agent

Requests test execution


TestExecutionRequest

Input validation using Pydantic


Docker Sandbox

Executes pytest inside container


TestExecutionResult

Structured output validation


Autonomous Agent

Decides whether tests passed or debugging is needed


Humare paas do main classes hain:
1. TestExecutionRequest — Docker ko kya execute karna hai?
2. TestExecutionResult — Docker execution ka result kya raha?

2. Imports ko samjho
Tumhare code ka first section:
from pathlib import Pathfrom typing import Literalfrom pydantic import (    BaseModel,    ConfigDict,    Field,    StrictInt,    StrictStr,    field_validator,)



Ek-ek karke samajhte hain.
A. Path
from pathlib import Path



Path Python ki built-in library ka part hai.

Iska use filesystem paths ko handle karne ke liye hota hai.

Example:
repository_path = Path("workspace/agent-test-repo")



Ye string jaisa path nahi hai. Ye ek Path object hai.

Iske through hum:
repository_path.exists()repository_path.is_dir()repository_path.resolve()



jaise operations kar sakte hain.

Real project mein iska use:

Docker runner ko pata hona chahiye ki kaunsi repository container ke andar mount karni hai.

For example:
Autonomous Software Engineering Agent/
│
├── sandbox/
├── agents/
└── workspace/
    └── agent-test-repo/
        ├── app/
        └── tests/


Yahan agent-test-repo ka path hum Path se represent karenge.

Important: Path automatically verify nahi karta ki directory exist karti hai ya safe hai. Ye validation Docker runner mein separately karenge.
B. Literal
from typing import Literal



Literal ka matlab hai kisi field ke liye sirf kuch predefined values allowed hongi.

Example:
status: Literal["passed", "failed", "timed_out", "error"]



Iska matlab status sirf in chaar values mein se ek ho sakta hai.

Valid:
status = "passed"status = "failed"



Invalid:
status = "running"status = "success"



Kyun?

Kyunki hum chahte hain ki poore project mein execution status consistent rahe.

Agar ek agent "success" return kare aur doosra "passed" expect kare, toh integration mein problems aa sakti hain.
C. BaseModel
from pydantic import BaseModel



Ye Pydantic ka base class hai.

Jab bhi hum Pydantic schema banate hain, generally BaseModel inherit karte hain.

Example:
class User(BaseModel):    name: str    age: int



Ab:
user = User(name="Kshitij", age=20)



Pydantic automatically input validate karega.

Agar:
user = User(name="Kshitij", age="hello")



Toh validation error aayega, kyunki "hello" integer nahi hai.

Simple definition: BaseModel humein structured data aur automatic validation provide karta hai.
D. ConfigDict
from pydantic import ConfigDict



Iska use Pydantic model ki configuration define karne ke liye hota hai.

Example:
model_config = ConfigDict(    extra="forbid",    validate_assignment=True,)



Isko hum aage detail mein samjhenge.
E. Field
from pydantic import Field



Field se hum model fields par additional restrictions laga sakte hain.

Example:
timeout_seconds: int = Field(    default=300,    ge=1,    le=1800,)



Meaning:
- Default value: 300 seconds.
- ge=1: minimum 1 second.
- le=1800: maximum 1800 seconds.
F. StrictInt and StrictStr
Ye strict data types hain.

Normal Pydantic validation kuch situations mein input ko convert kar sakti hai.

For example, normal integer field mein "100" string ko integer mein convert kiya ja sakta hai, depending on validation rules.

Lekin:
timeout_seconds: StrictInt



StrictInt ka matlab hai actual integer chahiye.
100       # Valid"100"     # Invalid100.5     # Invalid



Similarly:
command: list[StrictStr]



Command ke har argument ko string hona zaroori hai.

Example:
["python", "-m", "pytest"]



Valid hai.
G. field_validator
from pydantic import field_validator



Ye Pydantic V2 ka validator decorator hai.

Iska use tab hota hai jab normal type validation ke alawa humein apne custom rules lagane hote hain.

Example:
@field_validator("command")@classmethoddef validate_command(cls, command):    ...



Iska matlab Pydantic jab bhi command field validate karega, ye function bhi execute karega.

3. First class: TestExecutionRequest
Ab hum apni first class samajhte hain.
class TestExecutionRequest(BaseModel):    """Validated request for executing repository tests in Docker."""



Yahan hum TestExecutionRequest naam ki class bana rahe hain.

Ye class Docker runner ko batayegi ki tests execute karne ke liye kya information required hai.

BaseModel inherit karne ki wajah se ye Pydantic model ban jaati hai.
A. Model configuration
model_config = ConfigDict(    extra="forbid",    validate_assignment=True,)



Iske do important parts hain.

1. extra="forbid"

Suppose hamare model mein ye fields hain:
repository_pathcommandtimeout_seconds



Ab koi developer galti se extra field pass kar de:
request = TestExecutionRequest(    repository_path="workspace/agent-test-repo",    timeout_seconds=300,    unknown_field="hello",)



Pydantic is request ko reject karega.

Kyunki humne extra="forbid" lagaya hai.

Isse unexpected input silently accept nahi hota.

2. validate_assignment=True

Normally Pydantic object create hone ke baad assignment par har baar validation nahi karta.

Example:
request.timeout_seconds = -100



validate_assignment=True hone se assignment ke time bhi validation hogi.

Negative timeout reject ho jayega.

Ye important hai kyunki model create hone ke baad bhi uski values change ho sakti hain.

B. Repository path
repository_path: Path



Is field mein humein repository ka location dena hai.

Example:
request = TestExecutionRequest(    repository_path="workspace/agent-test-repo")



Pydantic is string ko Path object mein convert karta hai.

Internally iska type hoga:
<class 'pathlib.WindowsPath'>



Windows par.

Ye required field hai, kyunki humne iska default value nahi diya.

Agar repository path nahi diya toh Pydantic validation error dega.

Dhyan rahe: path ka valid format hona aur repository ka actually exist karna alag cheezein hain. Existence aur allowed workspace boundary Docker runner check karega.

C. Command
command: list[StrictStr] = Field(    default_factory=lambda: [        "python",        "-m",        "pytest",        "-q",    ])



Ye hamare request ka bahut important part hai.

Iska matlab hai command ek list of strings hogi.

Default command:
[    "python",    "-m",    "pytest",    "-q",]



Chalo iska meaning samjhte hain.
Argument	Meaning
python	Python interpreter run karo
-m	Python module execute karo
pytest	Pytest module run karo
-q	Quiet mode, concise output

Equivalent terminal command:
python -m pytest -q


List kyun use ki hai, string kyun nahi?

Imagine karo hum ye karte:
command = "python -m pytest"



Agar baad mein command ko shell ke through execute kiya gaya, toh untrusted input ke saath shell injection ka risk ho sakta hai.

Argument list ko Docker SDK ke exec_run jaise APIs mein shell parsing ke bina pass kiya ja sakta hai.

Example:
[    "python",    "-m",    "pytest",    "tests/"]



Isme tests/ pytest ko argument ke roop mein milta hai.

Important: Argument list use karna apne aap mein complete security guarantee nahi hai. Hum allowed commands aur arguments ko bhi validate karenge.

default_factory kyun use kiya?

Ek normal default list:
command = ["python", "-m", "pytest"]



Mutable object hai.

Agar multiple requests ke beech same list accidentally share ho jaaye toh unwanted modifications ka risk hota hai.

default_factory har new model instance ke liye fresh list banata hai.

Example:
request1 = TestExecutionRequest(    repository_path="repo1")request2 = TestExecutionRequest(    repository_path="repo2")



Dono ko separate command lists milengi.

lambda ek small anonymous function hai jo default list create karta hai.

D. Timeout
timeout_seconds: StrictInt = Field(    default=300,    ge=1,    le=1800,    description="Maximum execution time in seconds.",)



Iska matlab hai Docker container maximum kitni der tak tests execute kar sakta hai.

Default:
300 seconds = 5 minutes



Minimum:
1 second



Maximum:
1800 seconds = 30 minutes



Yahan:
- ge = Greater than or Equal to.
- le = Less than or Equal to.
Examples:
Input	Result
300	Valid
1	Valid
1800	Valid
0	Invalid
-10	Invalid
2000	Invalid
"300"	Invalid

Timeout kyun important hai?

Imagine karo GitHub repository mein kisi ne infinite loop likha:
while True:    pass



Agar timeout nahi hoga toh container continuously CPU consume kar sakta hai.

Timeout humein execution ko limit karne ka mechanism deta hai.

Lekin actual timeout enforcement Docker runner karega. Schema sirf valid timeout value accept karta hai.

4. Custom field validator
Ab ye code dekho:
@field_validator("command")@classmethoddef validate_command(cls, command: list[str]) -> list[str]:    if not command:        raise ValueError("Command cannot be empty.")    if any(not argument.strip() for argument in command):        raise ValueError("Command arguments cannot be empty.")    return command



Ye custom validation hai.

Pehle samjho:
@field_validator("command")



Iska matlab hai ye validator specifically command field ke liye hai.
@classmethod



Pydantic V2 ke field validators mein ye standard pattern hai. Isse function class ke through call ho sakta hai.
def validate_command(cls, command: list[str]) -> list[str]:



Function ko command list milti hai.
First condition
if not command:    raise ValueError("Command cannot be empty.")



Agar empty list aayi:
command = []



Toh error raise hoga.

Kyunki Docker ko execute karne ke liye command required hai.
Second condition
if any(not argument.strip() for argument in command):



Ye thoda advanced Python hai.

Example:
command = ["python", "", "pytest"]



Yahan empty string hai.

Ek aur example:
command = ["python", "   ", "pytest"]



Yahan spaces hain, lekin actual argument nahi hai.

strip() leading aur trailing whitespace remove karta hai.
"   ".strip()



Output:
""



any() check karta hai ki list mein koi bhi argument empty hai ya nahi.

Agar empty argument milta hai toh:
raise ValueError("Command arguments cannot be empty.")



Last line
return command



Agar validation successful hai toh original command return ho jaati hai.
Validator ka complete flow
Command received

Is command empty?
Yes

Reject request


No

Check each argument




Return validated command


5. Second class: TestExecutionResult
Ab first class Docker ko batati hai ki kya execute karna hai.

Second class batayegi ki execution ka result kya raha.
class TestExecutionResult(BaseModel):    """Structured result returned by the Docker test runner."""



Suppose Docker ne 10 tests execute kiye.

Result kuch aisa ho sakta hai:
{    "status": "passed",    "exit_code": 0,    "duration_seconds": 2.5,    "stdout": "10 passed",    "stderr": "",    "tests_collected": 10,    "tests_passed": 10,    "tests_failed": 0,    "tests_skipped": 0,    "error_message": None}



Ye information hum TestExecutionResult mein store karenge.
A. Configuration
model_config = ConfigDict(    extra="forbid",    validate_assignment=True,)



Same configuration jo first class mein thi.
- Extra fields reject hongi.
- Assignment ke time validation hogi.
B. Status
status: Literal[    "passed",    "failed",    "timed_out",    "error",]



Ye batata hai execution ka final outcome kya raha.
Status	Meaning
passed	Tests successfully pass hue
failed	Tests execute hue, lekin failures aaye
timed_out	Execution time limit cross ho gayi
error	Docker ya execution infrastructure mein error aaya

Example:
status = "passed"



Valid hai.
status = "running"



Invalid hai.

Humne running intentionally nahi rakha kyunki ye model final execution result represent karta hai, ongoing execution state nahi.
C. Exit code
exit_code: StrictInt | None = None



Ye operating system process ka exit code represent karta hai.

Python mein generally:
Exit code	Meaning
0	Success
Non-zero	Failure

Example:
exit_code = 0



Tests successful.
exit_code = 1



Tests failed.

StrictInt | None ka matlab?
- Integer allowed hai.
- None bhi allowed hai.
- String allowed nahi hai.
Timeout ke case mein exit code available na ho toh None rakh sakte hain.

D. Execution duration
duration_seconds: float = Field(ge=0)



Ye batata hai ki tests execute hone mein kitna time laga.

Example:
duration_seconds = 2.45



Matlab 2.45 seconds.

ge=0 ka matlab negative duration allowed nahi hai.

Valid:
0.02.45300.0



Invalid:
-2.0




E. stdout and stderr
stdout: str = ""stderr: str = ""



Ye operating system ke do output streams hain.

stdout — Standard Output

Jab program normal output deta hai.

Example:
print("10 passed")



Output stdout mein capture ho sakta hai.

stderr — Standard Error

Jab program errors ya diagnostic messages deta hai.

Example:
raise ValueError("Invalid input")



Exception traceback generally stderr mein ja sakta hai.

Docker runner in dono outputs ko capture karke result model mein store karega.

In dono ka default empty string hai.

Matlab agar output available nahi hai toh humein manually value dene ki zaroorat nahi.

6. Test statistics
Ab ye four fields dekho:
tests_collected: StrictInt | None = Field(default=None, ge=0)tests_passed: StrictInt | None = Field(default=None, ge=0)tests_failed: StrictInt | None = Field(default=None, ge=0)tests_skipped: StrictInt | None = Field(default=None, ge=0)



Inka use test report banane mein hoga.

Imagine karo pytest ne 10 tests collect kiye:
- 7 pass.
- 2 fail.
- 1 skip.
Toh:
tests_collected = 10tests_passed = 7tests_failed = 2tests_skipped = 1



ge=0 ka matlab negative count allowed nahi hai.

None kyun allowed hai?

Kyunki kabhi pytest execute hi nahi ho paata.

For example:
- Docker image missing.
- Container start nahi hua.
- Python interpreter unavailable.
Aise case mein test counts unknown honge.

Isliye None meaningful hai.

Important: Ye schema abhi counts ke beech mathematical consistency enforce nahi karta. For example, collected 10 aur pass 12 ko reject karne ka rule abhi nahi hai. Result parser mein hum aise consistency checks add kar sakte hain.

7. Error message
error_message: str | None = None



Agar execution ke dauran infrastructure error aaya toh uska message store kar sakte hain.

Example:
error_message = "Docker daemon is not available."



Successful execution mein:
error_message = None



Yahan None ka matlab hai koi separate infrastructure error message available nahi hai.

8. Ab dono classes ko practically samjho
Request example
Input
request = TestExecutionRequest(    repository_path="workspace/agent-test-repo",    command=["python", "-m", "pytest", "-q"],    timeout_seconds=300,)




Result example
Output
result = TestExecutionResult(    status="passed",    exit_code=0,    duration_seconds=2.45,    stdout="5 passed",    tests_collected=5,    tests_passed=5,    tests_failed=0,    tests_skipped=0,)




Notice the difference:
- Request tells the system what to do.
- Result tells the system what happened.
Ye distinction large-scale software architecture mein bahut important hai.
9. Production architecture mein iska actual role
Future mein humare agents ka flow kuch is tarah hoga:
1. Planning Agent implementation plan banayega.
2. Code Generation Agent patch generate karega.
3. Patch Manager patch apply karega.
4. Testing system TestExecutionRequest create karega.
5. Docker Runner validated request receive karega.
6. Container tests execute karega.
7. Result Parser output analyze karega.
8. TestExecutionResult return hoga.
9. Agar tests fail hue, Autonomous Debugging Agent ko failure details milengi.
Yaani ye schemas alag-alag modules ke beech ek contract establish karte hain'''