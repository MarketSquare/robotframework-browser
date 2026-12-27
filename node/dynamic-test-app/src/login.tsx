import React, { ChangeEvent, FormEvent, MouseEvent, useRef, useState } from 'react';

function goesInvisible(event: React.MouseEvent<HTMLButtonElement>) {
    event.persist();
    console.log('Going hidden in 1 second');
    setTimeout(() => {
        //@ts-expect-error TypeScript can't infer that the element has style
        event.target.style.visibility = 'hidden';
        console.log('Went hidden');
    }, 500);
}

function popup() {
    window.open('../static/popup.html', 'width=400,height=200,scrollbars=yes');
}

function ProgressBar() {
    const [width, setWidth] = useState(() => 10);
    const enabled = useRef(false);
    function frame() {
        if (enabled.current && width < 100) {
            setWidth(width + 1);
            console.log('width growing');
        }
    }
    React.useEffect(() => {
        const interval = setInterval(frame, 10);
        return () => clearInterval(interval);
    });
    return (
        <div
            id="progress"
            style={{
                position: 'absolute',
                top: '660px',
                left: '0px',
                width: '400px',
                height: '30px',
                backgroundColor: 'gray',
            }}
        >
            <div
                id="progress_bar"
                onClick={() => {
                    enabled.current = true;
                }}
                style={{ width: width + '%', height: '100%', backgroundColor: 'green' }}
            />
            <div style={{ textAlign: 'center', color: 'black' }}> {width}% </div>
        </div>
    );
}

async function sleep(ms: number) {
    return new Promise((resolve) => setTimeout(resolve, ms));
}

async function delayedRequest() {
    await sleep(200);
    console.log(await fetch('/api/get/json'));
}

async function delayedRequestBig() {
    await sleep(250);
    console.log(await fetch('/api/get/json/big'));
}

async function delayedRequestPost() {
    await sleep(200);
    console.log(
        await fetch('/api/post/json', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ data: 'test', kala: 'salmon' }),
        }),
    );
}

async function delayedRequestInvalidJsonPost() {
    await sleep(200);
    console.log(
        await fetch('/api/post/invalid-json', {
            method: 'POST',
            headers: { 'Content-Type': 'text/plain' },
            body: 'This is not valid JSON in body',
        }),
    );
}
function fileUploaded(
    uploadResultElement: React.RefObject<HTMLElement | null>,
    uploadSizeElement: React.RefObject<HTMLElement | null>,
    event: ChangeEvent<HTMLInputElement>,
) {
    const uploadResult = uploadResultElement.current;
    const uploadSize = uploadSizeElement.current;
    if (!uploadResult || !uploadSize) return;
    const files = event.target.files;
    let fileNames = '';
    if (files) {
        for (let i = 0; i < files.length; i++) {
            if (i > 0) {
                fileNames = `${fileNames},${files[i].name}`;
            } else {
                fileNames = files[i].name;
            }
        }
        uploadResult.innerHTML = fileNames;
        uploadSize.innerHTML = Array.from(files, (file) => file.size).join(',');
    } else {
        uploadResult.innerHTML = 'no uploaded file';
        uploadSize.innerHTML = '';
    }
}

function testPrompt(promptResultElement: React.RefObject<HTMLElement | null>) {
    const promptResult = promptResultElement.current;
    if (!promptResult) return;
    const input = prompt('Enter a value');
    if (input) promptResult.innerHTML = input;
    else promptResult.innerHTML = 'prompt_not_filled';
}

export default function Site() {
    const username = useRef('');
    const password = useRef('');

    const [submit, setSubmit] = useState(false);
    const uploadResult = React.createRef<HTMLDivElement>();
    const uploadSize = React.createRef<HTMLDivElement>();
    const promptResult = React.createRef<HTMLDivElement>();
    const networkPinger = React.createRef<HTMLDivElement>();
    const mouseDelayDiv = React.createRef<HTMLDivElement>();
    const clickCount = React.createRef<HTMLDivElement>();
    const mouseButton = React.createRef<HTMLDivElement>();
    const coordinatesDivX = React.createRef<HTMLDivElement>();
    const coordinatesDivY = React.createRef<HTMLDivElement>();
    const keypresses = React.createRef<HTMLDivElement>();
    const altKey = React.createRef<HTMLDivElement>();
    const shiftKey = React.createRef<HTMLDivElement>();
    const ctrlKey = React.createRef<HTMLDivElement>();
    const metaKey = React.createRef<HTMLDivElement>();

    let mouseDelay: number;
    let mouseDownTime: number;
    let click_Count = 0;
    let countKeyPress = 0;

    function eventMouseDown(e: MouseEvent<HTMLButtonElement>) {
        mouseDownTime = new Date().getTime();
        mouseButton.current!.innerHTML = '';
        const mouseButtons = ['left', 'middle', 'right'];
        mouseButton.current!.innerHTML = mouseButtons[e.button];
        console.log(
            `Mouse button: ${mouseButtons[e.button]}, X: ${e.pageX}, Y: ${e.pageY}, Time: ${new Date().toISOString()}`,
        );
        altKey.current!.innerHTML = e.altKey.toString();
        shiftKey.current!.innerHTML = e.shiftKey.toString();
        ctrlKey.current!.innerHTML = e.ctrlKey.toString();
        metaKey.current!.innerHTML = e.metaKey.toString();
        coordinatesDivX.current!.innerHTML = e.pageX.toString();
        coordinatesDivY.current!.innerHTML = e.pageY.toString();
        if (e.altKey && e.shiftKey) {
            throw new EvalError('You are not allowed to use this site');
        }
    }

    function eventMouseUp() {
        const mouseupTime = new Date().getTime();
        mouseDelay = mouseupTime - mouseDownTime;
        click_Count += 1;
        console.error(`${click_Count.toString()}`);
        console.warn(`${mouseDelay.toString()}`);
        clickCount.current!.innerHTML = click_Count.toString();
        mouseDelayDiv.current!.innerHTML = mouseDelay.toString();
    }

    const handleSubmit = (event: FormEvent<HTMLFormElement>) => {
        event.preventDefault();
        setSubmit(true);
    };

    function usernameChange(event: ChangeEvent<HTMLInputElement>) {
        username.current = event.target.value;
        countKeyPress += 1;
        keypresses.current!.innerHTML = countKeyPress.toString();
    }

    function passwordChange(event: ChangeEvent<HTMLInputElement>) {
        password.current = event.target.value;
    }

    function Body() {
        if (submit) return <PostSubmit />;
        else return <PreSubmit />;
    }

    function networkPing() {
        fetch('/api/get/json')
            .then(() => {
                networkPinger.current!.innerText = 'Online';
            })
            .catch(() => {
                networkPinger.current!.innerText = 'no connection';
            });
    }

    React.useEffect(() => {
        const interval = setInterval(networkPing, 500);
        return () => clearInterval(interval);
    }, []);

    function PreSubmit() {
        document.title = 'Login Page';
        const tableStyle = {
            fontSize: 'small',
        };
        return (
            <>
                <h1 id="heading1">Login Page</h1>
                <p>Please input your user name and password and click the login button.</p>
                <form name="login_form" onSubmit={handleSubmit}>
                    <table>
                        <tbody>
                            <tr>
                                <td>
                                    <label htmlFor="username_field">User Name:</label>
                                </td>
                                <td>
                                    <input id="username_field" size={30} type="text" onChange={usernameChange} />
                                </td>
                            </tr>
                            <tr>
                                <td>
                                    <label htmlFor="password_field">Password:</label>
                                </td>
                                <td>
                                    <input id="password_field" size={30} type="password" onChange={passwordChange} />
                                </td>
                            </tr>
                            <tr>
                                <td></td>
                                <td>
                                    <input id="login_button" type="submit" value="LOGIN" />
                                </td>
                            </tr>
                        </tbody>
                    </table>
                </form>
                <textarea id="textarea51" defaultValue="Some initial text" />
                <button id="goes_hidden" onClick={goesInvisible}>
                    Visible
                </button>
                <button id="pops_up" onClick={popup}>
                    Pops up a window
                </button>
                <button id="delayed_request" onClick={() => void delayedRequest()}>
                    Fires a request in 200ms
                </button>
                <button id="delayed_request_big" onClick={() => void delayedRequestBig()}>
                    Fires a big request in 250ms
                </button>
                <button id="delayed_request_post" onClick={() => void delayedRequestPost()}>
                    Fires a POST request in 200ms
                </button>
                <button id="delayed_request_invalid_json_post" onClick={() => void delayedRequestInvalidJsonPost()}>
                    Fires a POST request with invalid JSON in 200ms
                </button>{' '}
                <button id="alerts" onClick={() => alert('Am an alert')}>
                    Pops up an alert
                </button>
                <div id="prompt_result" ref={promptResult} />
                <button id="prompts" onClick={() => testPrompt(promptResult)}>
                    Pops up a prompt
                </button>
                <div id="network_pinger" ref={networkPinger}>
                    Online
                </div>
                <button id="ManyClass" className="pure-button another something kala">
                    Doesn't do anything
                </button>
                <button className="pure-button">Doesn't do anything</button>
                <button className="pure-button">Doesn't do anything</button>
                <button className="pure-button">Doesn't do anything</button>
                <button className="pure-button">Doesn't do anything</button>
                <button id="clickWithOptions" onMouseDown={eventMouseDown} onMouseUp={eventMouseUp}>
                    Click with Options
                </button>
                <button style={{ width: '0px', height: '0px', padding: '0px', border: '0px' }} id="no-size"></button>
                <button hidden={true} id="hidden-btn">
                    hidden=true
                </button>
                <button id="hidden-visibility-btn" style={{ visibility: 'hidden' }}>
                    visibility hidden
                </button>
                <button id="hidden-display-btn" style={{ display: 'none' }}>
                    display none
                </button>
                <table style={tableStyle}>
                    <tbody>
                        <tr>
                            <td>
                                <label htmlFor="upload_result">Upload Result:</label>
                            </td>
                            <td>
                                <div id="upload_result" ref={uploadResult} />
                                <div id="upload_size" ref={uploadSize} />
                            </td>
                        </tr>
                        <tr>
                            <td>
                                <label htmlFor="mouse_delay_time">Mouse Delay:</label>
                            </td>
                            <td>
                                <div id="mouse_delay_time" ref={mouseDelayDiv} />
                            </td>
                        </tr>
                        <tr>
                            <td>
                                <label htmlFor="mouse_button">Mouse Button:</label>
                            </td>
                            <td>
                                <div id="mouse_button" ref={mouseButton} />
                            </td>
                        </tr>
                        <tr>
                            <td>
                                <label htmlFor="coordinatesX">Coordinates X:</label>
                            </td>
                            <td>
                                <div id="coordinatesX" ref={coordinatesDivX} />
                            </td>
                        </tr>
                        <tr>
                            <td>
                                <label htmlFor="coordinatesY">Coordinates Y:</label>
                            </td>
                            <td>
                                <div id="coordinatesY" ref={coordinatesDivY} />
                            </td>
                        </tr>
                        <tr>
                            <td>
                                <label htmlFor="click_count">Click Count:</label>
                            </td>
                            <td>
                                <div id="click_count" ref={clickCount} />
                            </td>
                        </tr>
                        <tr>
                            <td>
                                <label htmlFor="countKeyPress">Keypresses:</label>
                            </td>
                            <td>
                                <div id="countKeyPress" ref={keypresses} />
                            </td>
                        </tr>
                        <tr>
                            <td>
                                <label htmlFor="alt_key">Alt Key:</label>
                            </td>
                            <td>
                                <div id="alt_key" ref={altKey} />
                            </td>
                        </tr>
                        <tr>
                            <td>
                                <label htmlFor="ctrl_key">Ctrl Key:</label>
                            </td>
                            <td>
                                <div id="ctrl_key" ref={ctrlKey} />
                            </td>
                        </tr>
                        <tr>
                            <td>
                                <label htmlFor="shift_key">Shift Key:</label>
                            </td>
                            <td>
                                <div id="shift_key" ref={shiftKey} />
                            </td>
                        </tr>
                        <tr>
                            <td>
                                <label htmlFor="meta_key">Meta Key:</label>
                            </td>
                            <td>
                                <div id="meta_key" ref={metaKey} />
                            </td>
                        </tr>
                    </tbody>
                </table>
                <label id="pet-select-label">Choose a pet:</label>
                <select name="pets" id="pet-select">
                    <option value="">--Please choose an option--</option>
                    <option value="dog">Dog</option>
                    <option value="cat">Cat</option>
                    <option value="hamster">Hamster</option>
                    <option value="parrot">Parrot</option>
                    <option value="spider">Spider</option>
                    <option value="goldfish">Goldfish</option>
                </select>
                <br></br>
                <input
                    type="file"
                    id="file_chooser"
                    name="file_chooser"
                    onChange={(event) => fileUploaded(uploadResult, uploadSize, event)}
                />
                <input
                    type="file"
                    id="multi_file_chooser"
                    name="multi_file_chooser"
                    multiple
                    onChange={(event) => fileUploaded(uploadResult, uploadSize, event)}
                />
                <a id="file_download" href="index.js" download="test_download_file.js">
                    Download file{' '}
                </a>
                <ProgressBar />
            </>
        );
    }

    function PostSubmit() {
        if (username.current == 'demo' && password.current == 'mode') {
            document.title = 'Welcome Page';
            return (
                <>
                    <h1>Welcome Page</h1>
                    <p>
                        Login succeeded. Now you can <a href=".">logout</a>.
                    </p>
                </>
            );
        } else {
            document.title = 'Error Page';
            return (
                <>
                    <h1>Error Page</h1>
                    <p>Login failed. Invalid user name and/or password.</p>
                </>
            );
        }
    }

    return <Body />;
}
